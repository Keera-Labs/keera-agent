import os
import tempfile

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.controllers.global_settings_controller import write_global_setting
from app.models.Agent import Agent
from databases.factories.project_factory import ProjectFactory
from tests.features.git_test_repo import committed_repo_path
from tests.test_case import TestCase


class TestAgentProviders(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.project = await ProjectFactory.new().create(path=committed_repo_path(self))

    async def test_create_codex_agent_persists_provider_and_builds_codex_command(self):
        response = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={
                "name": "Codex worker",
                "provider": "codex",
                "model": "gpt-5.6-terra",
                "complexity": "medium",
            },
        )

        response.assert_ok()
        attributes = response.json()["data"]["attributes"]
        self.assertEqual(attributes["provider"], "codex")
        self.assertEqual(attributes["model"], "gpt-5.6-terra")

        agent = await Agent.find(int(response.json()["data"]["id"]))
        self.assertTrue(
            agent.to_command().startswith(
                "codex --config check_for_update_on_startup=false --model gpt-5.6-terra"
            )
        )

    async def test_create_gemini_agent_uses_complexity_model_and_native_command(self):
        bin_dir = tempfile.mkdtemp()
        gemini = os.path.join(bin_dir, "gemini")
        with open(gemini, "w") as executable:
            executable.write("#!/bin/sh\n")
        os.chmod(gemini, 0o755)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
        response = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={"name": "Gemini worker", "provider": "gemini", "complexity": "easy"},
        )
        response.assert_ok()
        attributes = response.json()["data"]["attributes"]
        self.assertEqual(attributes["provider"], "gemini")
        self.assertEqual(attributes["model"], "gemini-3.8-flash")
        agent = await Agent.find(int(response.json()["data"]["id"]))
        command = agent.to_command()
        self.assertIn("GEMINI_CLI_HOME=", command)
        self.assertIn("gemini --model gemini-3.8-flash", command)
        self.assertNotIn("--worktree", command)

    async def test_legacy_saved_models_keep_gemini_defaults(self):
        await write_global_setting("provider_models", {"codex": ["custom"], "claude": ["custom"]})
        response = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={"name": "Gemini worker", "provider": "gemini", "complexity": "medium"},
        )
        response.assert_ok()
        self.assertEqual(response.json()["data"]["attributes"]["model"], "gemini-3.8-flash")

    async def test_missing_gemini_cli_trigger_returns_actionable_error(self):
        created = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={"name": "Gemini worker", "provider": "gemini", "complexity": "easy"},
        )
        agent_id = int(created.json()["data"]["id"])
        with tempfile.TemporaryDirectory() as directory:
            previous = os.environ.get("PATH", "")
            os.environ["PATH"] = directory
            try:
                response = await self.post(
                    f"/api/agents/{agent_id}/trigger", json={"message": "Work"}
                )
            finally:
                os.environ["PATH"] = previous
        response.assert_status(422)
        self.assertIn("Install @google/gemini-cli", response.json()["error"])
        self.assertIsNone((await Agent.find(agent_id)).session_id)

    async def test_create_defaults_to_codex(self):
        response = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={"name": "Default worker", "complexity": "medium"},
        )

        response.assert_ok()
        attributes = response.json()["data"]["attributes"]
        self.assertEqual(attributes["provider"], "codex")
        self.assertEqual(attributes["model"], "gpt-5.6-terra")

    async def test_create_rejects_model_from_another_provider(self):
        response = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={
                "name": "Wrong model",
                "provider": "codex",
                "model": "claude-opus-5",
                "complexity": "medium",
            },
        )

        response.assert_status(422)
        self.assertIn("not configured for codex", response.json()["error"])

    async def test_update_changes_provider_and_model_together(self):
        created = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={"name": "Switch me", "complexity": "medium"},
        )
        agent_id = int(created.json()["data"]["id"])

        response = await self.patch(
            f"/api/agents/{agent_id}",
            json={"provider": "codex", "model": "gpt-5.6-terra"},
        )

        response.assert_ok()
        self.assertEqual(response.json()["data"]["attributes"]["provider"], "codex")

    async def test_custom_global_model_can_be_selected(self):
        await write_global_setting(
            "provider_models",
            {"claude": ["claude-custom"], "codex": ["codex-custom"]},
        )

        response = await self.post(
            f"/api/projects/{self.project.id}/agents",
            json={
                "name": "Custom model",
                "provider": "codex",
                "model": "codex-custom",
                "complexity": "hard",
            },
        )

        response.assert_ok()
        attributes = response.json()["data"]["attributes"]
        self.assertEqual(attributes["model"], "codex-custom")
