import json
import os
import tempfile

from fastapi_startkit import Config

from app.actions.claude_hook_action import (
    AGENT_ID_ENV,
    AGENT_ID_HEADER,
    ClaudeHookAction,
    agent_env,
    hook_base_url,
)
from tests.test_case import TestCase

APP_URL = "http://example.test:4545"
BASE = "http://127.0.0.1:4545"


class TestClaudeHookAction(TestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self._original_url = Config.get("fastapi.app_url")
        self._original_hook_url = Config.get("fastapi.hook_url")
        Config.set("fastapi.app_url", APP_URL)
        Config.set("fastapi.hook_url", "")
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.settings_path = os.path.join(self.dir, ".claude", "settings.json")

    async def asyncTearDown(self):
        Config.set("fastapi.app_url", self._original_url)
        Config.set("fastapi.hook_url", self._original_hook_url)
        self._tmp.cleanup()
        await super().asyncTearDown()

    def _read(self) -> dict:
        with open(self.settings_path) as f:
            return json.load(f)

    def _stop_hooks(self, settings: dict) -> list:
        return [h for group in settings["hooks"]["Stop"] for h in group.get("hooks", [])]

    async def test_writes_stop_hook_url_from_config(self):
        self.assertTrue(ClaudeHookAction.prepare(self.dir).execute())
        urls = [h["url"] for h in self._stop_hooks(self._read())]
        self.assertIn(f"{BASE}/api/claude-stopped", urls)

    async def test_preserves_other_keys(self):
        os.makedirs(os.path.dirname(self.settings_path))
        with open(self.settings_path, "w") as f:
            json.dump({"permissions": {"allow": ["Bash"]}, "custom": 7}, f)

        ClaudeHookAction.prepare(self.dir).execute()

        settings = self._read()
        self.assertEqual(settings["permissions"], {"allow": ["Bash"]})
        self.assertEqual(settings["custom"], 7)
        self.assertIn(f"{BASE}/api/claude-stopped", [h["url"] for h in self._stop_hooks(settings)])

    async def test_idempotent_second_call_is_noop(self):
        self.assertTrue(ClaudeHookAction.prepare(self.dir).execute())
        self.assertFalse(ClaudeHookAction.prepare(self.dir).execute())

    async def test_updates_stale_hook_url_in_place(self):
        Config.set("fastapi.app_url", "http://old:1111")
        ClaudeHookAction.prepare(self.dir).execute()

        Config.set("fastapi.app_url", APP_URL)
        self.assertTrue(ClaudeHookAction.prepare(self.dir).execute())

        urls = [h["url"] for h in self._stop_hooks(self._read())]
        self.assertIn(f"{BASE}/api/claude-stopped", urls)
        self.assertNotIn("http://127.0.0.1:1111/api/claude-stopped", urls)

    async def test_tailnet_app_url_writes_loopback_hooks(self):
        Config.set("fastapi.app_url", "http://my-host.tail6b2d9f.ts.net:4545")
        ClaudeHookAction.prepare(self.dir).execute()

        hooks = [h for groups in self._read()["hooks"].values() for g in groups for h in g["hooks"]]
        self.assertTrue(hooks)
        for hook in hooks:
            self.assertTrue(hook["url"].startswith("http://127.0.0.1:4545/api/"), hook["url"])

    def test_hook_base_url_keeps_scheme_and_port_on_loopback(self):
        Config.set("fastapi.app_url", "https://192.168.1.20:8443/")
        self.assertEqual(hook_base_url(), "https://127.0.0.1:8443")

    def test_hook_base_url_without_port_uses_bare_loopback(self):
        Config.set("fastapi.app_url", "http://100.112.6.47")
        self.assertEqual(hook_base_url(), "http://127.0.0.1")

    async def test_hook_url_override_wins(self):
        Config.set("fastapi.hook_url", "http://localhost:9000/")
        ClaudeHookAction.prepare(self.dir).execute()

        urls = [h["url"] for h in self._stop_hooks(self._read())]
        self.assertIn("http://localhost:9000/api/claude-stopped", urls)

    async def test_does_not_write_mcp_servers(self):
        ClaudeHookAction.prepare(self.dir).execute()
        self.assertNotIn("mcpServers", self._read())

    def _groups_for(self, settings: dict, event: str, path: str) -> list:
        return [
            group
            for group in settings["hooks"][event]
            if any(h.get("url") == f"{BASE}{path}" for h in group.get("hooks", []))
        ]

    async def test_writes_agent_status_hooks_with_matchers(self):
        ClaudeHookAction.prepare(self.dir).execute()
        settings = self._read()

        expected = {
            "PreToolUse": "AskUserQuestion",
            "Notification": "permission_prompt|elicitation_dialog",
            "PostToolUse": None,
            "PermissionRequest": None,
            "UserPromptSubmit": None,
        }
        for event, matcher in expected.items():
            groups = self._groups_for(settings, event, "/api/agent-hook-events")
            self.assertEqual(len(groups), 1, event)
            self.assertEqual(groups[0].get("matcher"), matcher, event)

    async def test_attributed_hooks_send_agent_id_header_from_env(self):
        ClaudeHookAction.prepare(self.dir).execute()
        settings = self._read()

        stop = self._groups_for(settings, "Stop", "/api/claude-stopped")[0]["hooks"][0]
        self.assertEqual(stop["headers"], {AGENT_ID_HEADER: f"${AGENT_ID_ENV}"})
        self.assertEqual(stop["allowedEnvVars"], [AGENT_ID_ENV])

    async def test_upgrades_legacy_stop_hook_without_duplicating_it(self):
        os.makedirs(os.path.dirname(self.settings_path))
        with open(self.settings_path, "w") as f:
            legacy = {"type": "http", "url": f"{BASE}/api/claude-stopped"}
            json.dump({"hooks": {"Stop": [{"hooks": [legacy]}]}}, f)

        self.assertTrue(ClaudeHookAction.prepare(self.dir).execute())

        stop = self._stop_hooks(self._read())
        self.assertEqual(len(stop), 1)
        self.assertIn("headers", stop[0])
        self.assertFalse(ClaudeHookAction.prepare(self.dir).execute())

    async def test_preserves_user_defined_pre_tool_use_hooks(self):
        os.makedirs(os.path.dirname(self.settings_path))
        user_group = {"matcher": "Bash", "hooks": [{"type": "command", "command": "lint.sh"}]}
        with open(self.settings_path, "w") as f:
            json.dump({"hooks": {"PreToolUse": [user_group]}}, f)

        ClaudeHookAction.prepare(self.dir).execute()

        pre_tool_use = self._read()["hooks"]["PreToolUse"]
        self.assertIn(user_group, pre_tool_use)
        self.assertEqual(len(pre_tool_use), 2)

    async def test_keera_hooks_give_up_after_five_seconds(self):
        ClaudeHookAction.prepare(self.dir).execute()

        hooks = [h for groups in self._read()["hooks"].values() for g in groups for h in g["hooks"]]
        self.assertEqual({hook["timeout"] for hook in hooks}, {5})

    async def test_adds_the_timeout_without_touching_user_hooks(self):
        user_command = {"type": "command", "command": "lint.sh"}
        user_http = {"type": "http", "url": "http://127.0.0.1:9000/notify", "timeout": 30}
        self._write(
            {
                "hooks": {
                    "UserPromptSubmit": [
                        {"hooks": [{"type": "http", "url": f"{BASE}/api/agent-hook-events"}]},
                        {"hooks": [user_command, user_http]},
                    ]
                }
            }
        )

        self.assertTrue(ClaudeHookAction.prepare(self.dir).execute())

        groups = self._read()["hooks"]["UserPromptSubmit"]
        self.assertEqual(groups[0]["hooks"][0]["timeout"], 5)
        self.assertEqual(groups[1]["hooks"], [user_command, user_http])
        self.assertFalse(ClaudeHookAction.prepare(self.dir).execute())

    def test_agent_env_carries_agent_id(self):
        env = agent_env(42)
        self.assertEqual(env[AGENT_ID_ENV], "42")
        self.assertIn("PATH", env)

    async def test_preserves_unrelated_stop_hooks(self):
        os.makedirs(os.path.dirname(self.settings_path))
        with open(self.settings_path, "w") as f:
            json.dump(
                {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}, f
            )

        ClaudeHookAction.prepare(self.dir).execute()

        stop = self._stop_hooks(self._read())
        self.assertIn("echo hi", [h.get("command") for h in stop])
        self.assertIn(f"{BASE}/api/claude-stopped", [h.get("url") for h in stop])

    def _write(self, settings: dict):
        os.makedirs(os.path.dirname(self.settings_path))
        with open(self.settings_path, "w") as f:
            json.dump(settings, f)

    async def test_does_not_register_claude_started_hook(self):
        ClaudeHookAction.prepare(self.dir).execute()

        urls = [h["url"] for g in self._read()["hooks"]["UserPromptSubmit"] for h in g["hooks"]]
        self.assertEqual(urls, [f"{BASE}/api/agent-hook-events"])

    async def test_removes_stale_claude_started_hook_and_keeps_others(self):
        user_group = {"hooks": [{"type": "command", "command": "notify.sh"}]}
        mixed_group = {
            "hooks": [
                {"type": "http", "url": "http://127.0.0.1:8000/api/claude-started"},
                {"type": "command", "command": "log.sh"},
            ]
        }
        stale_group = {"hooks": [{"type": "http", "url": f"{BASE}/api/claude-started"}]}
        self._write({"hooks": {"UserPromptSubmit": [stale_group, user_group, mixed_group]}})

        self.assertTrue(ClaudeHookAction.prepare(self.dir).execute())

        groups = self._read()["hooks"]["UserPromptSubmit"]
        urls = [h.get("url") for g in groups for h in g["hooks"]]
        self.assertNotIn(f"{BASE}/api/claude-started", urls)
        self.assertNotIn("http://127.0.0.1:8000/api/claude-started", urls)
        self.assertIn(user_group, groups)
        self.assertIn({"hooks": [{"type": "command", "command": "log.sh"}]}, groups)
        self.assertEqual(
            len(self._groups_for(self._read(), "UserPromptSubmit", "/api/agent-hook-events")), 1
        )
        self.assertFalse(ClaudeHookAction.prepare(self.dir).execute())

    async def test_removing_last_claude_started_hook_drops_empty_event(self):
        stale_group = {"hooks": [{"type": "http", "url": f"{BASE}/api/claude-started"}]}
        hooks: dict = {"UserPromptSubmit": [stale_group]}

        self.assertTrue(
            ClaudeHookAction._remove_hook(hooks, "UserPromptSubmit", "/api/claude-started")
        )
        self.assertEqual(hooks, {})
        self.assertFalse(
            ClaudeHookAction._remove_hook(hooks, "UserPromptSubmit", "/api/claude-started")
        )
