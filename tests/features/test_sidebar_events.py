from fastapi_startkit.application import app
from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.actions.agent_delete_action import AgentDeleteAction
from app.actions.agent_question_action import settle_pending_questions
from app.actions.agent_status_action import notify_agent_status
from app.domain.agents.queues import background_queue
from app.events.sidebar_events import (
    SIDEBAR_CHANGED_EVENT,
    SidebarScope,
    broadcast_sidebar_changed,
)
from app.models.AgentQuestion import AgentQuestion
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from databases.factories.task_factory import TaskFactory
from tests.test_case import TestCase


class _RecordingReverbServer:
    def __init__(self):
        self.broadcasts: list[tuple[str, str, dict]] = []

    async def broadcast_to_channel(self, channel: str, event: str, data: dict) -> None:
        self.broadcasts.append((channel, event, data))


class TestSidebarEvents(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.reverb = _RecordingReverbServer()
        self._original_reverb = app().make("reverb.server")
        app().bind("reverb.server", self.reverb)
        self.project = await ProjectFactory.new().create()

    async def asyncTearDown(self):
        app().bind("reverb.server", self._original_reverb)
        await super().asyncTearDown()

    def channels(self) -> list[str]:
        return [channel for channel, _, _ in self.reverb.broadcasts]

    async def test_broadcast_publishes_project_on_the_scope_channel(self):
        await broadcast_sidebar_changed(SidebarScope.AGENTS, 7)
        await background_queue.drain()

        self.assertEqual(
            self.reverb.broadcasts,
            [("sidebar-agents", SIDEBAR_CHANGED_EVENT, {"project_id": 7})],
        )

    async def test_agent_status_change_broadcasts_agents_scope_for_its_project(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, status="running")

        await notify_agent_status(agent, "waiting")
        await background_queue.drain()

        self.assertIn("sidebar-agents", self.channels())

    async def test_global_agent_status_change_broadcasts_engineering_manager_scope(self):
        agent = await AgentFactory.new().create(project_id=None, status="running")

        await notify_agent_status(agent, "idle")
        await background_queue.drain()

        self.assertIn("sidebar-engineering-manager", self.channels())

    async def test_settling_a_pending_question_broadcasts_inbox_scope(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, status="needs_input")
        await AgentQuestion.create(
            {
                "agent_id": agent.id,
                "project_id": self.project.id,
                "kind": "question",
                "question": "Proceed?",
                "options": [],
                "multi_select": False,
                "status": "pending",
            }
        )

        await settle_pending_questions(agent.id)
        await background_queue.drain()

        self.assertIn("sidebar-inbox", self.channels())

    async def test_post_tool_use_without_pending_questions_does_not_broadcast_inbox(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, status="running")

        response = await self.post(
            "/api/agent-hook-events",
            json={"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": "/tmp/x"},
            headers={"X-Keera-Agent-Id": str(agent.id)},
        )
        await background_queue.drain()

        response.assert_ok()
        self.assertNotIn("sidebar-inbox", self.channels())

    async def test_asking_a_question_broadcasts_inbox_scope(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, status="running")

        response = await self.post(
            "/api/agent-hook-events",
            json={
                "hook_event_name": "PreToolUse",
                "cwd": "/tmp/x",
                "tool_name": "AskUserQuestion",
                "tool_use_id": "toolu_ask",
                "tool_input": {"questions": [{"question": "Go?", "header": "Q", "options": []}]},
            },
            headers={"X-Keera-Agent-Id": str(agent.id)},
        )
        await background_queue.drain()

        response.assert_ok()
        self.assertIn("sidebar-inbox", self.channels())

    async def test_deleting_an_agent_broadcasts_agents_and_inbox_scopes(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, status="needs_input")

        await AgentDeleteAction(agent, "test").execute()

        self.assertIn("sidebar-agents", self.channels())
        self.assertIn("sidebar-inbox", self.channels())

    def broadcasts_on(self, channel: str) -> list[dict]:
        return [data for name, _, data in self.reverb.broadcasts if name == channel]

    async def test_creating_a_task_broadcasts_tasks_scope_for_its_project(self):
        response = await self.post(
            f"/api/projects/{self.project.id}/tasks", json={"title": "Broadcast me"}
        )

        response.assert_ok()
        self.assertIn({"project_id": self.project.id}, self.broadcasts_on("sidebar-tasks"))

    async def test_updating_a_task_broadcasts_tasks_scope_for_its_project(self):
        task = await TaskFactory.new().create(project_id=self.project.id)

        response = await self.patch(f"/api/tasks/{task.id}", json={"complexity": "easy"})

        response.assert_ok()
        self.assertIn({"project_id": self.project.id}, self.broadcasts_on("sidebar-tasks"))

    async def test_hiding_a_project_broadcasts_projects_scope(self):
        response = await self.patch(
            f"/api/projects/{self.project.id}/visibility", json={"hidden": True}
        )

        response.assert_ok()
        self.assertIn({"project_id": self.project.id}, self.broadcasts_on("sidebar-projects"))

    async def test_updating_a_project_broadcasts_projects_scope(self):
        response = await self.patch(f"/api/projects/{self.project.id}", json={"workspace_id": None})

        response.assert_ok()
        self.assertIn({"project_id": self.project.id}, self.broadcasts_on("sidebar-projects"))
