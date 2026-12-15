import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.actions.agent_create_action import AgentCreateAction
from app.actions.agent_delete_action import AgentDeleteAction
from app.controllers.global_settings_controller import write_global_setting
from app.models.GlobalSettings import GlobalSettings
from app.requests.agent_requests import AgentStoreRequest
from app.services.claude_config_dir import (
    CODEX_HOME_ENV,
    CONFIG_DIR_ENV,
    GEMINI_CLI_HOME_ENV,
    cleanup_per_agent_claude_config_dir,
    ensure_per_agent_claude_config_dir,
    provider_config_env,
)
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase

URL = "/api/global-settings"
SETTINGS_KEYS = [
    "default_provider",
    "enforce_default_provider",
    "provider_distribution",
    "distribution_providers",
    "provider_enabled",
    "provider_config_dirs",
    "claude_separate_config_per_agent",
]


class TestAiModelsGlobalSettings(TestCase):
    async def asyncTearDown(self):
        await GlobalSettings.where_in("key", SETTINGS_KEYS).delete()
        await super().asyncTearDown()

    async def test_get_includes_new_keys_and_cli_status(self):
        with mock.patch(
            "app.infrastructure.ai.cli_status.shutil.which",
            side_effect=lambda name, path=None: (
                f"/usr/local/bin/{name}" if name in ("claude", "codex") else None
            ),
        ):
            response = await self.get(URL)

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["provider_enabled"], {"codex": True, "claude": True, "gemini": True})
        self.assertEqual(
            data["provider_config_dirs"],
            {"codex": "~/.codex", "claude": "~/.claude", "gemini": "~/.gemini"},
        )
        self.assertFalse(data["claude_separate_config_per_agent"])

        by_slug = {p["slug"]: p for p in data["providers"]}
        self.assertTrue(by_slug["claude"]["cli_available"])
        self.assertEqual(by_slug["claude"]["cli_binary"], "claude")
        self.assertIn("Claude Code CLI", by_slug["claude"]["cli_status"])
        self.assertTrue(by_slug["codex"]["cli_available"])
        self.assertFalse(by_slug["gemini"]["cli_available"])
        self.assertIsNone(by_slug["gemini"]["cli_binary"])
        self.assertIn("Not installed", by_slug["gemini"]["cli_status"])

    async def test_patch_persists_provider_enabled_config_dirs_auto_and_separate_config(self):
        response = await self.client.patch(
            URL,
            json={
                "default_provider": "claude",
                "provider_distribution": "auto",
                "provider_enabled": {"gemini": False},
                "provider_config_dirs": {"claude": "~/.claude-work", "codex": "~/.codex-alt"},
                "claude_separate_config_per_agent": True,
            },
        )

        self.assertEqual(response.status_code, 200)
        data = (await self.get(URL)).json()
        self.assertEqual(data["default_provider"], "claude")
        self.assertEqual(data["provider_distribution"], "auto")
        self.assertEqual(data["provider_enabled"], {"codex": True, "claude": True, "gemini": False})
        self.assertEqual(data["provider_config_dirs"]["claude"], "~/.claude-work")
        self.assertEqual(data["provider_config_dirs"]["codex"], "~/.codex-alt")
        self.assertEqual(data["provider_config_dirs"]["gemini"], "~/.gemini")
        self.assertTrue(data["claude_separate_config_per_agent"])

    async def test_patch_rejects_disabling_default_provider(self):
        response = await self.client.patch(
            URL,
            json={"default_provider": "codex", "provider_enabled": {"codex": False}},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("Default provider", response.json()["error"])

    async def test_patch_rejects_disabling_current_default_provider_alone(self):
        response = await self.client.patch(
            URL,
            json={"provider_enabled": {"codex": False}},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("Default provider 'codex' must be enabled", response.json()["error"])

    async def test_patch_rejects_switching_default_provider_to_disabled_provider(self):
        disable_resp = await self.client.patch(
            URL,
            json={"provider_enabled": {"gemini": False}},
        )
        self.assertEqual(disable_resp.status_code, 200)

        switch_resp = await self.client.patch(URL, json={"default_provider": "gemini"})
        self.assertEqual(switch_resp.status_code, 422)
        self.assertIn("Default provider 'gemini' must be enabled", switch_resp.json()["error"])

        enable_and_switch = await self.client.patch(
            URL,
            json={"default_provider": "gemini", "provider_enabled": {"gemini": True}},
        )
        self.assertEqual(enable_and_switch.status_code, 200)
        self.assertEqual(enable_and_switch.json()["default_provider"], "gemini")
        self.assertTrue(enable_and_switch.json()["provider_enabled"]["gemini"])

    async def test_read_global_settings_always_enables_default_provider(self):
        await write_global_setting("default_provider", "claude")
        await write_global_setting(
            "provider_enabled", {"codex": True, "claude": False, "gemini": True}
        )

        data = (await self.get(URL)).json()
        self.assertEqual(data["default_provider"], "claude")
        self.assertTrue(data["provider_enabled"]["claude"])
        claude_entry = next(p for p in data["providers"] if p["slug"] == "claude")
        self.assertTrue(claude_entry["enabled"])

    async def test_patch_rejects_disabling_all_providers(self):
        response = await self.client.patch(
            URL,
            json={"provider_enabled": {"codex": False, "claude": False, "gemini": False}},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("At least one provider", response.json()["error"])

    async def test_patch_rejects_unknown_provider_in_enabled_and_config_dirs(self):
        res_enabled = await self.client.patch(URL, json={"provider_enabled": {"nope": False}})
        self.assertEqual(res_enabled.status_code, 422)
        self.assertIn("nope", res_enabled.json()["error"])

        res_dirs = await self.client.patch(URL, json={"provider_config_dirs": {"nope": "~/nope"}})
        self.assertEqual(res_dirs.status_code, 422)
        self.assertIn("nope", res_dirs.json()["error"])

    async def test_patch_resets_blank_config_dir_to_default(self):
        await self.client.patch(URL, json={"provider_config_dirs": {"claude": "~/.claude-work"}})
        response = await self.client.patch(URL, json={"provider_config_dirs": {"claude": "   "}})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider_config_dirs"]["claude"], "~/.claude")


class TestAiModelsSpawnBehavior(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.project = await ProjectFactory.new().create()
        await write_global_setting("max_agents_per_project", 10)

    async def _spawn(self, **fields):
        request = AgentStoreRequest(name="Worker", complexity="medium", **fields)
        return await AgentCreateAction(project_id=self.project.id, request=request).execute()

    async def test_rejects_explicit_disabled_provider(self):
        await write_global_setting(
            "provider_enabled", {"codex": True, "claude": True, "gemini": False}
        )

        with self.assertRaisesRegex(ValueError, "disabled"):
            await self._spawn(provider="gemini")

    async def test_auto_distribution_spreads_across_enabled_providers(self):
        await write_global_setting("provider_distribution", "auto")
        await write_global_setting(
            "provider_enabled", {"codex": True, "claude": True, "gemini": False}
        )

        spawned = [(await self._spawn()).provider for _ in range(4)]
        self.assertEqual(spawned, ["codex", "claude", "codex", "claude"])

    async def test_enforce_default_provider_wins_over_auto_distribution(self):
        await write_global_setting("default_provider", "claude")
        await write_global_setting("enforce_default_provider", True)
        await write_global_setting("provider_distribution", "auto")

        spawned = [(await self._spawn()).provider for _ in range(3)]
        self.assertEqual(spawned, ["claude", "claude", "claude"])

    async def test_provider_config_env_uses_custom_global_dirs(self):
        await write_global_setting(
            "provider_config_dirs",
            {
                "claude": "~/.claude-custom",
                "codex": "~/.codex-custom",
                "gemini": "~/.gemini-custom",
            },
        )
        claude = await AgentFactory.new().create(project_id=self.project.id, provider="claude")
        codex = await AgentFactory.new().create(project_id=self.project.id, provider="codex")
        gemini = await AgentFactory.new().create(project_id=self.project.id, provider="gemini")

        self.assertEqual(
            await provider_config_env(claude, self.project),
            {CONFIG_DIR_ENV: os.path.expanduser("~/.claude-custom")},
        )
        self.assertEqual(
            await provider_config_env(codex, self.project),
            {CODEX_HOME_ENV: os.path.expanduser("~/.codex-custom")},
        )
        self.assertEqual(
            await provider_config_env(gemini, self.project),
            {GEMINI_CLI_HOME_ENV: os.path.expanduser("~/.gemini-custom")},
        )

    async def test_claude_separate_config_per_agent_creates_unique_dirs(self):
        await write_global_setting("claude_separate_config_per_agent", True)
        first = await AgentFactory.new().create(project_id=self.project.id, provider="claude")
        second = await AgentFactory.new().create(project_id=self.project.id, provider="claude")

        with (
            tempfile.TemporaryDirectory() as storage_dir,
            mock.patch(
                "app.services.claude_config_dir.PER_AGENT_CLAUDE_STORAGE_DIR",
                Path(storage_dir),
            ),
        ):
            first_env = await provider_config_env(first, self.project)
            second_env = await provider_config_env(second, self.project)

            self.assertIn(CONFIG_DIR_ENV, first_env)
            self.assertIn(CONFIG_DIR_ENV, second_env)
            self.assertNotEqual(first_env[CONFIG_DIR_ENV], second_env[CONFIG_DIR_ENV])
            self.assertTrue(os.path.isdir(first_env[CONFIG_DIR_ENV]))
            self.assertTrue(os.path.isdir(second_env[CONFIG_DIR_ENV]))
            self.assertEqual(Path(first_env[CONFIG_DIR_ENV]).parent, Path(storage_dir))
            self.assertEqual(Path(second_env[CONFIG_DIR_ENV]).parent, Path(storage_dir))

    async def test_cleanup_per_agent_claude_config_dir_preserves_symlink_targets(self):
        with (
            tempfile.TemporaryDirectory() as base_dir,
            tempfile.TemporaryDirectory() as storage_dir,
        ):
            base = Path(base_dir)
            settings_file = base / "settings.json"
            settings_file.write_text('{"ok": true}')
            skills_dir = base / "skills"
            skills_dir.mkdir()
            skill_file = skills_dir / "example.md"
            skill_file.write_text("skill content")

            agent_dir = Path(
                ensure_per_agent_claude_config_dir(
                    42, base_dir=str(base), storage=Path(storage_dir)
                )
            )
            self.assertTrue(agent_dir.is_dir())
            self.assertTrue((agent_dir / "settings.json").is_symlink())
            self.assertTrue((agent_dir / "skills").is_symlink())

            self.assertTrue(cleanup_per_agent_claude_config_dir(42, storage=Path(storage_dir)))
            self.assertFalse(agent_dir.exists())
            self.assertFalse(cleanup_per_agent_claude_config_dir(42, storage=Path(storage_dir)))
            self.assertEqual(settings_file.read_text(), '{"ok": true}')
            self.assertEqual(skill_file.read_text(), "skill content")

    async def test_agent_delete_action_cleans_up_per_agent_claude_config_dir(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, provider="claude")

        with (
            tempfile.TemporaryDirectory() as base_dir,
            tempfile.TemporaryDirectory() as storage_dir,
            mock.patch(
                "app.services.claude_config_dir.PER_AGENT_CLAUDE_STORAGE_DIR",
                Path(storage_dir),
            ),
        ):
            base = Path(base_dir)
            settings_file = base / "settings.json"
            settings_file.write_text('{"keep": true}')
            agent_dir = Path(ensure_per_agent_claude_config_dir(agent.id, base_dir=str(base)))
            self.assertTrue(agent_dir.is_dir())

            await AgentDeleteAction(agent, "done").execute()

            self.assertFalse(agent_dir.exists())
            self.assertEqual(settings_file.read_text(), '{"keep": true}')

    async def test_provider_config_env_explicit_none_skips_agent_config_dir(self):
        claude = await AgentFactory.new().create(project_id=self.project.id, provider="claude")

        with mock.patch(
            "app.services.claude_config_dir.agent_config_dir", new=mock.AsyncMock()
        ) as mocked_dir:
            result = await provider_config_env(claude, self.project, resolved_claude_dir=None)

        self.assertEqual(result, {})
        mocked_dir.assert_not_awaited()


class TestSettingsOpenDirectoryController(TestCase):
    async def asyncTearDown(self):
        await GlobalSettings.where_in("key", ["provider_config_dirs"]).delete()
        await super().asyncTearDown()

    async def test_opens_configured_provider_directory(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            mock.patch(
                "app.application.api.settings.controllers.open_directory_controller.subprocess.Popen"
            ) as popen,
        ):
            await write_global_setting("provider_config_dirs", {"claude": directory})
            response = await self.client.post(
                "/api/settings/open-directory", json={"path": directory}
            )

        resolved = str(Path(directory).resolve())
        expected_cmd = (
            ["open", "--", resolved] if sys.platform == "darwin" else ["xdg-open", resolved]
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["opened"], resolved)
        popen.assert_called_once_with(
            expected_cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    async def test_rejects_unlisted_directory(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            mock.patch(
                "app.application.api.settings.controllers.open_directory_controller.subprocess.Popen"
            ) as popen,
        ):
            response = await self.client.post(
                "/api/settings/open-directory", json={"path": directory}
            )

        self.assertEqual(response.status_code, 403)
        self.assertIn("error", response.json())
        popen.assert_not_called()

    async def test_rejects_app_bundle_even_when_configured(self):
        with (
            tempfile.TemporaryDirectory() as parent,
            mock.patch(
                "app.application.api.settings.controllers.open_directory_controller.subprocess.Popen"
            ) as popen,
        ):
            bundle = Path(parent) / "Calculator.app"
            bundle.mkdir()
            await write_global_setting("provider_config_dirs", {"claude": str(bundle)})
            response = await self.client.post(
                "/api/settings/open-directory", json={"path": str(bundle)}
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())
        popen.assert_not_called()

    async def test_rejects_symlink_to_app_bundle(self):
        with (
            tempfile.TemporaryDirectory() as parent,
            mock.patch(
                "app.application.api.settings.controllers.open_directory_controller.subprocess.Popen"
            ) as popen,
        ):
            bundle = Path(parent) / "Calculator.app"
            bundle.mkdir()
            link = Path(parent) / "claude-link"
            link.symlink_to(bundle)
            await write_global_setting("provider_config_dirs", {"claude": str(link)})
            response = await self.client.post(
                "/api/settings/open-directory", json={"path": str(link)}
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())
        popen.assert_not_called()

    async def test_rejects_missing_configured_directory(self):
        missing = "/nonexistent-keera-path-9999"
        await write_global_setting("provider_config_dirs", {"claude": missing})
        with mock.patch(
            "app.application.api.settings.controllers.open_directory_controller.subprocess.Popen"
        ) as popen:
            response = await self.client.post(
                "/api/settings/open-directory", json={"path": missing}
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())
        popen.assert_not_called()
