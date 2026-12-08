from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.domain.agents.constants.engineering_manager import ENGINEERING_MANAGER_AGENT_TYPE
from app.models.Agent import Agent
from app.models.Project import Project
from app.models.Task import Task
from databases.factories.project_factory import ProjectFactory
from databases.factories.task_factory import TaskFactory
from tests.test_case import TestCase


class TestMcpGlobalTools(TestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.created_project_ids: list[int] = []
        self.created_agent_ids: list[int] = []
        self.created_task_ids: list[int] = []

    async def asyncTearDown(self):
        for tid in self.created_task_ids:
            await Task.where("id", tid).delete()
        for aid in self.created_agent_ids:
            await Agent.where("id", aid).delete()
        await (
            Agent.where_null("project_id")
            .where("agent_type", ENGINEERING_MANAGER_AGENT_TYPE)
            .delete()
        )
        for pid in self.created_project_ids:
            await Project.where("id", pid).delete()
        await super().asyncTearDown()

    async def _call_tool(self, name: str, arguments: dict) -> str:
        response = await self.client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("error", payload)
        return payload["result"]["content"][0]["text"]

    async def test_list_projects_reports_running_and_idle_counts(self):
        running_project = await ProjectFactory.new().create(
            name="Alpha Running",
            slug="alpha-running-mcp",
            path="/tmp/alpha-running-mcp",
            claude_status="running",
        )
        idle_project = await ProjectFactory.new().create(
            name="Beta Idle",
            slug="beta-idle-mcp",
            path="/tmp/beta-idle-mcp",
            claude_status="idle",
        )
        self.created_project_ids.extend([running_project.id, idle_project.id])

        agent = await Agent.create(
            {
                "project_id": running_project.id,
                "name": "Alpha Worker",
                "agent_type": "software_engineer",
                "provider": "claude",
                "model": "claude-sonnet-5",
                "status": "running",
            }
        )
        self.created_agent_ids.append(agent.id)

        all_text = await self._call_tool("list_projects", {})
        self.assertIn("Alpha Running", all_text)
        self.assertIn("Beta Idle", all_text)
        self.assertIn("status: running", all_text)
        self.assertIn("status: idle", all_text)

        running_only = await self._call_tool("list_projects", {"status": "running"})
        self.assertIn("Alpha Running", running_only)
        self.assertNotIn("Beta Idle", running_only)

        idle_only = await self._call_tool("list_projects", {"status": "idle"})
        self.assertIn("Beta Idle", idle_only)
        self.assertNotIn("Alpha Running", idle_only)

    async def test_get_global_status_shows_all_projects_and_single_project_detail(self):
        project = await ProjectFactory.new().create(
            name="Gamma Core",
            slug="gamma-core-mcp",
            path="/tmp/gamma-core-mcp",
            claude_status="running",
        )
        self.created_project_ids.append(project.id)

        agent = await Agent.create(
            {
                "project_id": project.id,
                "name": "Gamma PM",
                "agent_type": "pm",
                "provider": "codex",
                "model": "gpt-5.6-luna",
                "status": "running",
            }
        )
        self.created_agent_ids.append(agent.id)

        task = await TaskFactory.new().create(
            project_id=project.id,
            title="Ship global dashboard",
            status="in_progress",
        )
        self.created_task_ids.append(task.id)

        global_text = await self._call_tool("get_global_status", {})
        self.assertIn("Global Keera Status", global_text)
        self.assertIn("Gamma Core", global_text)
        self.assertIn("Gamma PM", global_text)
        self.assertIn("Ship global dashboard", global_text)

        single_text = await self._call_tool("get_global_status", {"project_id": project.id})
        self.assertIn("Project 'Gamma Core'", single_text)
        self.assertIn("Gamma PM", single_text)
        self.assertIn("Ship global dashboard", single_text)

    async def test_list_tasks_and_list_agents_work_globally_without_project_path(self):
        p1 = await ProjectFactory.new().create(
            name="Delta One", slug="delta-one-mcp", path="/tmp/delta-one-mcp"
        )
        p2 = await ProjectFactory.new().create(
            name="Delta Two", slug="delta-two-mcp", path="/tmp/delta-two-mcp"
        )
        self.created_project_ids.extend([p1.id, p2.id])

        t1 = await TaskFactory.new().create(
            project_id=p1.id, title="Task in Delta One", status="in_progress"
        )
        t2 = await TaskFactory.new().create(
            project_id=p2.id, title="Task in Delta Two", status="pending"
        )
        self.created_task_ids.extend([t1.id, t2.id])

        a1 = await Agent.create(
            {
                "project_id": p1.id,
                "name": "Delta One Eng",
                "agent_type": "software_engineer",
                "provider": "claude",
                "model": "claude-sonnet-5",
                "status": "running",
            }
        )
        a2 = await Agent.create(
            {
                "project_id": p2.id,
                "name": "Delta Two QA",
                "agent_type": "qa",
                "provider": "codex",
                "model": "gpt-5.6-luna",
                "status": "idle",
            }
        )
        self.created_agent_ids.extend([a1.id, a2.id])
        await EngineeringManagerProvisionAction.prepare().handle()

        tasks_text = await self._call_tool("list_tasks", {})
        self.assertIn("[Delta One]", tasks_text)
        self.assertIn("Task in Delta One", tasks_text)
        self.assertIn("[Delta Two]", tasks_text)
        self.assertIn("Task in Delta Two", tasks_text)

        scoped_tasks = await self._call_tool("list_tasks", {"project_id": p1.id})
        self.assertIn("Task in Delta One", scoped_tasks)
        self.assertNotIn("Task in Delta Two", scoped_tasks)

        agents_text = await self._call_tool("list_agents", {})
        self.assertIn("Global agents:", agents_text)
        self.assertIn("Engineering Manager", agents_text)
        self.assertIn("Delta One Eng", agents_text)
        self.assertIn("Delta Two QA", agents_text)

        scoped_agents = await self._call_tool("list_agents", {"project_id": p2.id})
        self.assertIn("Delta Two QA", scoped_agents)
        self.assertNotIn("Delta One Eng", scoped_agents)
