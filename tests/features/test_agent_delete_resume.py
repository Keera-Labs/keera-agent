import asyncio
import json
import tempfile
from unittest.mock import AsyncMock, patch

from fastapi_startkit.application import app
from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.actions.agent_delete_action import AgentDeleteAction
from app.actions.agent_message_send_action import AgentMessageSendAction
from app.actions.agent_status_action import live_agent
from app.domain.tasks.exceptions import StaleTaskWrite
from app.domain.tasks.models import Task, TaskEvent
from app.domain.tasks.services.task_writes import write_task
from app.mcp.tools import DeleteAgentTool
from app.models.Agent import Agent
from app.models.AgentRelayMessage import AgentRelayMessage
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from databases.factories.task_factory import TaskFactory
from tests.test_case import TestCase


def _spawn_patch():
    return patch("app.controllers.agent_trigger_controller._spawn_headless_agent", new=AsyncMock())


def _failing_close_agent():
    return patch.object(
        app().make("terminal"), "close_agent", side_effect=RuntimeError("pty stuck")
    )


def _failing_requeue():
    return patch(
        "app.actions.agent_delete_action.write_task",
        side_effect=StaleTaskWrite("task kept changing"),
    )


def _failing_requeue_event():
    return patch(
        "app.actions.agent_delete_action.record_task_event", side_effect=RuntimeError("db busy")
    )


def _failing_relay_send():
    return patch.object(AgentMessageSendAction, "execute", side_effect=RuntimeError("relay down"))


class TestAgentDeleteResumesAfterFailure(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.project = await ProjectFactory.new().create(path=tempfile.mkdtemp())
        self.pm = await AgentFactory.new().create(
            project_id=self.project.id, agent_type="pm", use_worktree=False
        )
        self.task = await TaskFactory.new().create(
            project_id=self.project.id, status="acked", branch=None
        )
        self.agent = await AgentFactory.new().create(
            project_id=self.project.id,
            task_id=self.task.id,
            orchestrator_id=self.pm.id,
            worktree_branch="task/half-done",
            use_worktree=False,
        )
        await Task.where("id", self.task.id).update({"assignees": json.dumps([self.agent.name])})

    async def _fail_first_delete(self, failure) -> None:
        with failure, _spawn_patch(), self.assertRaises(Exception):
            await AgentDeleteAction(await Agent.find(self.agent.id), "stuck").execute()

    async def _reports(self) -> list[str]:
        rows = await AgentRelayMessage.where("to_agent_id", self.pm.id).get()
        return [r.content for r in rows if r.from_agent_id == self.agent.id]

    async def _assert_teardown_completed_once(self) -> None:
        task = await Task.find(self.task.id)
        self.assertEqual(task.status, "created")
        self.assertEqual(task.assignees, [])
        [event] = await TaskEvent.where("task_id", self.task.id).get()
        self.assertEqual((event.from_status, event.to_status), ("acked", "created"))
        [report] = await self._reports()
        self.assertIn(f"agent deleted: {self.agent.name} (stuck)", report)
        self.assertIn(f"task #{self.task.id} is now created", report)
        agent = await Agent.find(self.agent.id)
        self.assertEqual(agent.deleted_reason, "stuck")
        self.assertEqual(agent.status, "deleted")
        self.assertIsNone(agent.task_id)
        self.assertIsNone(await live_agent(self.agent.id).first())

    async def test_ui_delete_finishes_after_the_pty_close_failed(self):
        await self._fail_first_delete(_failing_close_agent())
        self.assertEqual(await TaskEvent.where("task_id", self.task.id).count(), 0)

        with _spawn_patch():
            response = await self.client.delete(f"/api/agents/{self.agent.id}")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["teardown_finished"])
        await self._assert_teardown_completed_once()

    async def test_mcp_delete_finishes_after_the_requeue_failed(self):
        await self._fail_first_delete(_failing_requeue())
        self.assertEqual((await Task.find(self.task.id)).status, "acked")
        self.assertEqual(await self._reports(), [])

        with _spawn_patch():
            response = await DeleteAgentTool().handle(
                {"agent_id": self.agent.id, "reason": "again"}
            )

        self.assertIn("has been deleted", response.to_content()[0]["text"])
        await self._assert_teardown_completed_once()

    async def test_retry_sends_the_report_without_requeueing_again(self):
        await self._fail_first_delete(_failing_relay_send())
        self.assertEqual(await TaskEvent.where("task_id", self.task.id).count(), 1)
        self.assertEqual(await self._reports(), [])

        with _spawn_patch():
            await AgentDeleteAction(await Agent.find(self.agent.id), "again").execute()

        await self._assert_teardown_completed_once()

    async def test_concurrent_retries_finish_the_teardown_once(self):
        await self._fail_first_delete(_failing_requeue())
        loaded = await Agent.find(self.agent.id)

        with _spawn_patch():
            results = await asyncio.gather(
                *(AgentDeleteAction(loaded, f"retry {n}").execute() for n in range(3))
            )

        self.assertIn(True, results)
        await self._assert_teardown_completed_once()

    async def test_finished_teardown_is_not_repeated_over_mcp(self):
        with _spawn_patch():
            await DeleteAgentTool().handle({"agent_id": self.agent.id, "reason": "stuck"})
            response = await DeleteAgentTool().handle({"agent_id": self.agent.id})

        self.assertIn("already been deleted", response.to_content()[0]["text"])
        await self._assert_teardown_completed_once()

    async def test_retry_after_the_requeue_event_failed_records_the_real_prior_status(self):
        await self._fail_first_delete(_failing_requeue_event())
        task = await Task.find(self.task.id)
        self.assertEqual((task.status, task.assignees), ("acked", [self.agent.name]))
        self.assertEqual(await TaskEvent.where("task_id", self.task.id).count(), 0)

        with _spawn_patch():
            await AgentDeleteAction(await Agent.find(self.agent.id), "again").execute()

        await self._assert_teardown_completed_once()

    async def _retry_after_reassigning(self, holds_task: bool) -> None:
        await self._fail_first_delete(_failing_close_agent())
        successor = await AgentFactory.new().create(
            project_id=self.project.id,
            task_id=self.task.id if holds_task else None,
            use_worktree=False,
        )
        await write_task(
            await Task.find(self.task.id), {"status": "assigned", "assignees": [successor.name]}
        )
        if holds_task:
            await Agent.where("id", self.agent.id).update(
                {"teardown_task_version": str((await Task.find(self.task.id)).updated_at)}
            )

        with _spawn_patch():
            finished = await AgentDeleteAction(await Agent.find(self.agent.id), "again").execute()

        self.assertTrue(finished)
        task = await Task.find(self.task.id)
        self.assertEqual((task.status, task.assignees), ("assigned", [successor.name]))
        self.assertEqual(await TaskEvent.where("task_id", self.task.id).count(), 0)
        self.assertEqual(len(await self._reports()), 1)

    async def test_retry_leaves_a_reassigned_task_alone(self):
        await self._retry_after_reassigning(holds_task=False)

    async def test_retry_leaves_a_task_held_by_another_live_agent_alone(self):
        await self._retry_after_reassigning(holds_task=True)

    async def test_delete_reports_a_teardown_still_held_by_another_caller(self):
        await self._fail_first_delete(_failing_close_agent())
        await Agent.where("id", self.agent.id).update({"teardown_requeue": "claimed"})

        with _spawn_patch():
            finished = await AgentDeleteAction(await Agent.find(self.agent.id), "again").execute()
            response = await DeleteAgentTool().handle({"agent_id": self.agent.id})

        self.assertFalse(finished)
        self.assertIn("still finishing its teardown", response.to_content()[0]["text"])
        self.assertEqual(await self._reports(), [])
