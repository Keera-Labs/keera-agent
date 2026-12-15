import asyncio
import os
import tempfile
from unittest import mock

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.controllers import shell_controller
from app.domain.settings.constants.terminal_settings import TERMINAL_SETTINGS_KEY
from app.domain.settings.services.terminal_launch_service import TerminalLaunchService
from app.models.GlobalSettings import GlobalSettings
from databases.factories.project_factory import ProjectFactory
from tests.features.git_test_repo import GitTestRepo
from tests.features.test_command_run_controller import ControllerWebSocket
from tests.test_case import TestCase
from tests.test_terminal_shared_pty import _until


class TestTerminalSettingsController(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await GlobalSettings.where("key", TERMINAL_SETTINGS_KEY).delete()
        self.sockets: list[tuple[ControllerWebSocket, asyncio.Task]] = []

    async def asyncTearDown(self):
        for ws, task in self.sockets:
            ws.disconnect()
            await asyncio.wait_for(task, 10)
        await GlobalSettings.where("key", TERMINAL_SETTINGS_KEY).delete()
        await super().asyncTearDown()

    async def test_show_returns_defaults_when_unconfigured(self):
        response = await self.get("/api/settings/terminal")

        response.assert_ok()
        attrs = response.json()["data"]["attributes"]
        self.assertEqual(attrs["default_shell"], "zsh")
        self.assertEqual(attrs["custom_shell_path"], "")
        self.assertEqual(attrs["custom_shell_args"], [])
        self.assertTrue(attrs["track_commands"])
        self.assertEqual(attrs["default_profile"], "zsh")
        self.assertEqual(attrs["external_terminal"], "ghostty")
        self.assertEqual(attrs["env"], [])
        self.assertEqual([p["id"] for p in attrs["profiles"]], ["zsh", "bash", "fish", "tmux"])

    async def test_update_persists_partial_and_full_changes(self):
        response = await self.patch(
            "/api/settings/terminal",
            json={
                "default_shell": "custom",
                "custom_shell_path": "/bin/bash",
                "custom_shell_args": ["--noprofile", "--norc"],
                "track_commands": False,
                "default_profile": "bash",
                "external_terminal": "iterm",
                "env": [{"key": "KEERA_TEST_VAR", "value": "hello-world"}],
            },
        )

        response.assert_ok()
        attrs = response.json()["data"]["attributes"]
        self.assertEqual(attrs["default_shell"], "custom")
        self.assertEqual(attrs["custom_shell_path"], "/bin/bash")
        self.assertEqual(attrs["custom_shell_args"], ["--noprofile", "--norc"])
        self.assertFalse(attrs["track_commands"])
        self.assertEqual(attrs["default_profile"], "bash")
        self.assertEqual(attrs["external_terminal"], "iterm")
        self.assertEqual(attrs["env"], [{"key": "KEERA_TEST_VAR", "value": "hello-world"}])

        fetched = await self.get("/api/settings/terminal")
        fetched.assert_ok()
        self.assertEqual(fetched.json()["data"]["attributes"], attrs)

    async def test_rejects_explicit_null_on_non_nullable_fields(self):
        for payload in (
            {"default_shell": None},
            {"custom_shell_path": None},
            {"custom_shell_args": None},
            {"track_commands": None},
            {"default_profile": None},
            {"profiles": None},
            {"external_terminal": None},
            {"env": None},
        ):
            response = await self.patch("/api/settings/terminal", json=payload)
            response.assert_status(422)

    async def test_rejects_invalid_shell_and_custom_path(self):
        invalid_payloads = [
            {"default_shell": "powershell"},
            {"default_shell": "custom", "custom_shell_path": ""},
            {"default_shell": "custom", "custom_shell_path": "/bin/bash\x00"},
            {"default_shell": "custom", "custom_shell_path": "/bin/bash\nwhoami"},
            {"default_shell": "custom", "custom_shell_path": "/bin/bash;id"},
            {"default_shell": "custom", "custom_shell_path": "../bin/bash"},
            {
                "default_shell": "custom",
                "custom_shell_path": "/bin/bash",
                "custom_shell_args": ["--login\x00"],
            },
            {"external_terminal": "alacritty"},
        ]
        for payload in invalid_payloads:
            response = await self.patch("/api/settings/terminal", json=payload)
            response.assert_status(422)
            body = response.json()
            self.assertIn("error", body)
            self.assertIn("errors", body)

    async def test_rejects_invalid_profiles_and_env_vars(self):
        invalid_payloads = [
            {"profiles": []},
            {"default_profile": "missing-profile"},
            {
                "profiles": [
                    {"id": "dup", "name": "A", "glyph": "$", "command": "/bin/bash", "args": []},
                    {"id": "dup", "name": "B", "glyph": "$", "command": "/bin/bash", "args": []},
                ],
                "default_profile": "dup",
            },
            {"env": [{"key": "1INVALID", "value": "x"}]},
            {"env": [{"key": "BAD-KEY", "value": "x"}]},
            {"env": [{"key": "LD_PRELOAD", "value": "/tmp/evil.so"}]},
            {"env": [{"key": "KEERA_AGENT_ID", "value": "999"}]},
            {"env": [{"key": "FOO", "value": "bar\x00baz"}]},
            {"env": [{"key": "FOO", "value": "1"}, {"key": "FOO", "value": "2"}]},
        ]
        for payload in invalid_payloads:
            response = await self.patch("/api/settings/terminal", json=payload)
            response.assert_status(422)
            body = response.json()
            self.assertIn("error", body)
            self.assertIn("errors", body)

    async def test_shell_pty_honors_saved_profile_and_env_vars(self):
        repo = GitTestRepo(self).init()
        repo.write("README.md", "hello\n")
        repo.commit_all("initial")
        project = await ProjectFactory.new().create(path=str(repo.root))
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)

        patch_res = await self.patch(
            "/api/settings/terminal",
            json={
                "default_shell": "bash",
                "default_profile": "custom-bash",
                "track_commands": True,
                "profiles": [
                    {
                        "id": "custom-bash",
                        "name": "Custom Bash",
                        "glyph": "$",
                        "command": "/bin/bash",
                        "args": ["-l"],
                    }
                ],
                "env": [{"key": "KEERA_CUSTOM_ENV", "value": "terminal-works"}],
            },
        )
        patch_res.assert_ok()

        with mock.patch.dict(os.environ, {"SHELL": "/bin/sh", "HOME": home.name}):
            ws = ControllerWebSocket()
            task = asyncio.create_task(shell_controller.attach(ws, project.slug))
            self.sockets.append((ws, task))

            ws.type('echo "env=$KEERA_CUSTOM_ENV track=$KEERA_TRACK_COMMANDS"\r')
            self.assertTrue(
                await _until(
                    lambda: "env=terminal-works track=1" in ws.received.decode(errors="replace"),
                    10,
                ),
                ws.received.decode(errors="replace"),
            )

    async def test_agent_launch_honors_shell_and_env_and_protects_internal_keys(self):
        await self.patch(
            "/api/settings/terminal",
            json={
                "default_shell": "custom",
                "custom_shell_path": "/bin/bash",
                "custom_shell_args": ["--noprofile"],
                "env": [{"key": "CUSTOM_AGENT_FLAG", "value": "enabled"}],
            },
        )

        launch = await TerminalLaunchService().resolve_agent_launch(
            {
                "KEERA_AGENT_ID": "42",
                "KEERA_AGENT_TOKEN": "secret-token",
                "CLAUDE_CONFIG_DIR": "/tmp/claude",
            }
        )

        self.assertEqual(launch.shell, "/bin/bash")
        self.assertEqual(launch.args, ["--noprofile"])
        self.assertEqual(launch.env["CUSTOM_AGENT_FLAG"], "enabled")
        self.assertEqual(launch.env["KEERA_AGENT_ID"], "42")
        self.assertEqual(launch.env["KEERA_AGENT_TOKEN"], "secret-token")
        self.assertEqual(launch.env["CLAUDE_CONFIG_DIR"], "/tmp/claude")

    async def test_launch_falls_back_gracefully_when_binary_is_missing(self):
        await self.patch(
            "/api/settings/terminal",
            json={
                "default_shell": "custom",
                "custom_shell_path": "/nonexistent/keera-missing-shell",
                "custom_shell_args": ["--login"],
            },
        )

        shell_launch = await TerminalLaunchService().resolve_shell_launch({"SHELL": "/bin/bash"})
        self.assertEqual(shell_launch.shell, "/bin/bash")
        self.assertEqual(shell_launch.args, ["-l"])

        agent_launch = await TerminalLaunchService().resolve_agent_launch({"SHELL": "/bin/bash"})
        self.assertIsNone(agent_launch.shell)
        self.assertEqual(agent_launch.args, [])
