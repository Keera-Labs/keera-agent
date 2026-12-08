import json
import os
import tempfile

from app.actions.mcp_setting_write_action import MCP_KEY
from app.domain.agents.constants.engineering_manager import ENGINEERING_MANAGER_AGENT_TYPE
from app.models.Agent import Agent
from tests.test_case import TestCase

URL = "/api/engineering-manager"


class TestEngineeringManagerController(TestCase):
    async def asyncTearDown(self):
        await (
            Agent.where_null("project_id")
            .where("agent_type", ENGINEERING_MANAGER_AGENT_TYPE)
            .delete()
        )
        await super().asyncTearDown()

    async def test_show_provisions_single_global_engineering_manager(self):
        first = await self.get(URL)
        self.assertEqual(first.status_code, 200)
        attrs = first.json()["data"]["attributes"]
        self.assertEqual(attrs["name"], "Engineering Manager")
        self.assertEqual(attrs["agent_type"], ENGINEERING_MANAGER_AGENT_TYPE)
        self.assertTrue(attrs["working_directory"])
        self.assertTrue(attrs["system_prompt"])

        second = await self.get(URL)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["data"]["attributes"]["id"], attrs["id"])

        agent = await Agent.find(attrs["id"])
        self.assertIsNone(agent.project_id)
        self.assertFalse(bool(agent.use_worktree))

    async def test_update_persists_directory_instructions_provider_and_syncs_global_mcp(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target_dir = os.path.join(tmpdir, "em-workspace")
            response = await self.client.patch(
                URL,
                json={
                    "working_directory": target_dir,
                    "system_prompt": "Track all project memories in MEMORY.md.",
                    "provider": "claude",
                    "model": "claude-sonnet-5",
                    "thinking_level": "high",
                    "dangerously_skip_permissions": False,
                    "create_directory": True,
                },
            )
            self.assertEqual(response.status_code, 200)
            attrs = response.json()["data"]["attributes"]
            self.assertEqual(attrs["working_directory"], target_dir)
            self.assertEqual(attrs["system_prompt"], "Track all project memories in MEMORY.md.")
            self.assertEqual(attrs["provider"], "claude")
            self.assertEqual(attrs["model"], "claude-sonnet-5")
            self.assertEqual(attrs["thinking_level"], "high")
            self.assertFalse(attrs["dangerously_skip_permissions"])

            self.assertTrue(os.path.isdir(target_dir))
            mcp_file = os.path.join(target_dir, ".mcp.json")
            self.assertTrue(os.path.isfile(mcp_file))
            mcp_data = json.loads(open(mcp_file).read())
            entry = mcp_data["mcpServers"][MCP_KEY]
            self.assertEqual(entry["type"], "http")
            self.assertTrue(entry["url"].endswith("/mcp"))
            self.assertNotIn("X-Project-Path", entry["headers"])

            hooks_file = os.path.join(target_dir, ".claude", "settings.json")
            self.assertTrue(os.path.isfile(hooks_file))

            reloaded = await self.get(URL)
            self.assertEqual(reloaded.status_code, 200)
            self.assertEqual(reloaded.json()["data"]["attributes"]["working_directory"], target_dir)
            self.assertEqual(
                reloaded.json()["data"]["attributes"]["system_prompt"],
                "Track all project memories in MEMORY.md.",
            )

    async def test_update_rejects_empty_directory(self):
        response = await self.client.patch(URL, json={"working_directory": "   "})
        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())

    async def test_update_rejects_unconfigured_model(self):
        response = await self.client.patch(
            URL,
            json={"provider": "claude", "model": "nonexistent-model-xyz"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())

    async def test_restart_endpoint_returns_engineering_manager(self):
        response = await self.client.post(f"{URL}/restart")
        self.assertEqual(response.status_code, 200)
        attrs = response.json()["data"]["attributes"]
        self.assertEqual(attrs["agent_type"], ENGINEERING_MANAGER_AGENT_TYPE)
        self.assertIsNone(attrs["session_id"])

    async def test_engineering_manager_page_renders_inertia_component(self):
        response = await self.client.get(
            "/engineering-manager",
            headers={"X-Inertia": "true"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["component"], "EngineeringManager")
        self.assertIn("engineering_manager", payload["props"])

    async def test_hook_events_update_global_engineering_manager_status(self):
        em = (await self.get(URL)).json()["data"]["attributes"]
        agent_id = em["id"]

        hook_res = await self.client.post(
            "/api/agent-hook-events",
            headers={"X-Keera-Agent-Id": str(agent_id)},
            json={"hook_event_name": "UserPromptSubmit", "cwd": "/tmp"},
        )
        self.assertEqual(hook_res.status_code, 200)

        after_start = (await self.get(URL)).json()["data"]["attributes"]
        self.assertEqual(after_start["status"], "running")

        stop_res = await self.client.post(
            "/api/claude-stopped",
            headers={"X-Keera-Agent-Id": str(agent_id)},
            json={"cwd": "/tmp"},
        )
        self.assertEqual(stop_res.status_code, 200)
