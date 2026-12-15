import datetime
import json
import tempfile
import tomllib
from pathlib import Path

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.settings.actions.mcp_config_sync_action import McpConfigSyncAction
from app.domain.settings.data.mcp_config_writer import SyncableMcpServer
from app.domain.settings.models import ProjectMcpOverride
from app.infrastructure.services.mcp.provider_config_writer import (
    ProviderMcpConfigWriter,
    sync_claude_mcp_json,
    sync_codex_config_toml,
    sync_gemini_settings_json,
)
from databases.factories.mcp_server_factory import McpServerFactory
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase


class TestMcpProviderConfigWriter(TestCase, DatabaseTransaction):
    def test_claude_mcp_json_preserves_keera_and_unmanaged_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = Path(tmp)
            mcp_path = project_dir / ".mcp.json"
            existing = {
                "mcpServers": {
                    "keera-agent-mcp": {
                        "type": "http",
                        "url": "http://127.0.0.1:4545/mcp",
                    },
                    "manual-custom": {
                        "command": "node",
                        "args": ["custom.js"],
                    },
                }
            }
            mcp_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")

            servers = [
                SyncableMcpServer(
                    name="github",
                    transport="stdio",
                    command="npx",
                    args=["-y", "@modelcontextprotocol/server-github"],
                    url=None,
                    env={"GITHUB_TOKEN": "tok"},
                    enabled=True,
                    providers=["claude", "codex"],
                ),
                SyncableMcpServer(
                    name="linear",
                    transport="http",
                    command=None,
                    args=[],
                    url="https://mcp.linear.app/sse",
                    env={},
                    enabled=True,
                    providers=["claude"],
                ),
                SyncableMcpServer(
                    name="disabled-one",
                    transport="stdio",
                    command="uvx",
                    args=[],
                    url=None,
                    env={},
                    enabled=False,
                    providers=["claude"],
                ),
            ]

            changed = sync_claude_mcp_json(
                project_dir, servers, {"github", "linear", "disabled-one"}
            )
            self.assertTrue(changed)

            written = json.loads(mcp_path.read_text(encoding="utf-8"))
            self.assertIn("keera-agent-mcp", written["mcpServers"])
            self.assertIn("manual-custom", written["mcpServers"])
            self.assertEqual(
                written["mcpServers"]["github"],
                {
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-github"],
                    "env": {"GITHUB_TOKEN": "tok"},
                },
            )
            self.assertEqual(
                written["mcpServers"]["linear"],
                {"type": "http", "url": "https://mcp.linear.app/sse"},
            )
            self.assertNotIn("disabled-one", written["mcpServers"])

            second_run = sync_claude_mcp_json(
                project_dir, servers, {"github", "linear", "disabled-one"}
            )
            self.assertFalse(second_run)

    def test_codex_config_toml_preserves_other_sections_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.toml"
            config_path.write_text(
                'model = "gpt-5"\n\n[mcp_servers.keera-agent-mcp]\nurl = "http://127.0.0.1:4545/mcp"\n',
                encoding="utf-8",
            )

            servers = [
                SyncableMcpServer(
                    name="github",
                    transport="stdio",
                    command="npx",
                    args=["-y", "@modelcontextprotocol/server-github"],
                    url=None,
                    env={"GITHUB_TOKEN": "secret"},
                    enabled=True,
                    providers=["codex"],
                ),
                SyncableMcpServer(
                    name="claude-only",
                    transport="http",
                    command=None,
                    args=[],
                    url="https://example.com/mcp",
                    env={},
                    enabled=True,
                    providers=["claude"],
                ),
            ]

            changed = sync_codex_config_toml(config_path, servers, {"github", "claude-only"})
            self.assertTrue(changed)

            parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["model"], "gpt-5")
            self.assertIn("keera-agent-mcp", parsed["mcp_servers"])
            self.assertEqual(parsed["mcp_servers"]["github"]["command"], "npx")
            self.assertEqual(
                parsed["mcp_servers"]["github"]["args"],
                ["-y", "@modelcontextprotocol/server-github"],
            )
            self.assertEqual(
                parsed["mcp_servers"]["github"]["env"],
                {"GITHUB_TOKEN": "secret"},
            )
            self.assertNotIn("claude-only", parsed["mcp_servers"])

            self.assertFalse(
                sync_codex_config_toml(config_path, servers, {"github", "claude-only"})
            )

    def test_gemini_settings_json_preserves_keera_and_other_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / ".gemini" / "settings.json"
            settings_path.parent.mkdir(parents=True)
            settings_path.write_text(
                json.dumps(
                    {
                        "general": {"enableAutoUpdate": False},
                        "mcpServers": {
                            "keera": {"httpUrl": "http://127.0.0.1:4545/mcp"},
                        },
                    }
                ),
                encoding="utf-8",
            )

            servers = [
                SyncableMcpServer(
                    name="remote-docs",
                    transport="http",
                    command=None,
                    args=[],
                    url="https://docs.example.com/mcp",
                    env={},
                    enabled=True,
                    providers=["gemini"],
                ),
            ]

            self.assertTrue(sync_gemini_settings_json(settings_path, servers, {"remote-docs"}))
            parsed = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["general"], {"enableAutoUpdate": False})
            self.assertIn("keera", parsed["mcpServers"])
            self.assertEqual(
                parsed["mcpServers"]["remote-docs"],
                {"httpUrl": "https://docs.example.com/mcp"},
            )
            self.assertFalse(sync_gemini_settings_json(settings_path, servers, {"remote-docs"}))

    async def test_sync_action_respects_project_overrides_and_project_only_servers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_dir = root / "repo"
            project_dir.mkdir()
            codex_path = root / "codex" / "config.toml"
            gemini_path = root / "gemini" / ".gemini" / "settings.json"

            project = await ProjectFactory.new().create(path=str(project_dir))
            global_server = await McpServerFactory.new().create(
                name="github-sync",
                command="npx",
                args=["server-github"],
                enabled=True,
                providers=["claude", "codex", "gemini"],
            )
            await McpServerFactory.new().create(
                project_id=project.id,
                name="project-postgres",
                command="uvx",
                args=["mcp-server-postgres"],
                enabled=True,
                providers=["claude"],
            )
            await ProjectMcpOverride.create(
                {
                    "project_id": project.id,
                    "mcp_server_id": global_server.id,
                    "enabled": False,
                }
            )

            writer = ProviderMcpConfigWriter(
                codex_config_path=codex_path,
                gemini_settings_path=gemini_path,
                use_defaults=False,
            )
            project_result = await McpConfigSyncAction.prepare(
                writer=writer, project_id=project.id
            ).handle()
            self.assertEqual(project_result["projects"], 1)
            self.assertEqual(project_result["codex"], 0)
            self.assertEqual(project_result["gemini"], 0)
            self.assertFalse(codex_path.exists())
            self.assertFalse(gemini_path.exists())

            project_mcp = json.loads((project_dir / ".mcp.json").read_text(encoding="utf-8"))
            self.assertNotIn("github-sync", project_mcp["mcpServers"])
            self.assertIn("project-postgres", project_mcp["mcpServers"])

            global_result = await McpConfigSyncAction.prepare(writer=writer).handle()
            self.assertEqual(global_result["codex"], 1)
            self.assertEqual(global_result["gemini"], 1)

            codex_data = tomllib.loads(codex_path.read_text(encoding="utf-8"))
            self.assertIn("github-sync", codex_data["mcp_servers"])
            self.assertNotIn("project-postgres", codex_data["mcp_servers"])

            gemini_data = json.loads(gemini_path.read_text(encoding="utf-8"))
            self.assertIn("github-sync", gemini_data["mcpServers"])
            self.assertNotIn("project-postgres", gemini_data["mcpServers"])

    def test_malformed_existing_config_files_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_dir = root / "repo"
            project_dir.mkdir()
            claude_path = project_dir / ".mcp.json"
            claude_raw = "{ invalid json"
            claude_path.write_text(claude_raw, encoding="utf-8")

            gemini_path = root / "gemini" / "settings.json"
            gemini_path.parent.mkdir(parents=True)
            gemini_raw = "[1, 2, 3]"
            gemini_path.write_text(gemini_raw, encoding="utf-8")

            codex_path = root / "codex" / "config.toml"
            codex_path.parent.mkdir(parents=True)
            codex_raw = "[mcp_servers\nbroken = true\n"
            codex_path.write_text(codex_raw, encoding="utf-8")

            servers = [
                SyncableMcpServer(
                    name="github",
                    transport="stdio",
                    command="npx",
                    args=["server-github"],
                    url=None,
                    env={},
                    enabled=True,
                    providers=["claude", "codex", "gemini"],
                )
            ]

            self.assertFalse(sync_claude_mcp_json(project_dir, servers, {"github"}))
            self.assertEqual(claude_path.read_text(encoding="utf-8"), claude_raw)

            self.assertFalse(sync_gemini_settings_json(gemini_path, servers, {"github"}))
            self.assertEqual(gemini_path.read_text(encoding="utf-8"), gemini_raw)

            self.assertFalse(sync_codex_config_toml(codex_path, servers, {"github"}))
            self.assertEqual(codex_path.read_text(encoding="utf-8"), codex_raw)

    def test_codex_config_toml_preserves_datetime_date_and_time_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.toml"
            config_path.write_text(
                "\n".join(
                    [
                        'model = "gpt-5"',
                        "updated_at = 2026-12-15T10:30:00Z",
                        "local_dt = 2026-12-15T10:30:00",
                        "release_date = 2026-12-15",
                        "daily_time = 09:15:00",
                        "",
                        "[mcp_servers.keera-agent-mcp]",
                        'url = "http://127.0.0.1:4545/mcp"',
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            servers = [
                SyncableMcpServer(
                    name="github",
                    transport="stdio",
                    command="npx",
                    args=["server-github"],
                    url=None,
                    env={},
                    enabled=True,
                    providers=["codex"],
                )
            ]

            self.assertTrue(sync_codex_config_toml(config_path, servers, {"github"}))
            parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(
                parsed["updated_at"],
                datetime.datetime(2026, 12, 15, 10, 30, 0, tzinfo=datetime.timezone.utc),
            )
            self.assertEqual(parsed["local_dt"], datetime.datetime(2026, 12, 15, 10, 30, 0))
            self.assertEqual(parsed["release_date"], datetime.date(2026, 12, 15))
            self.assertEqual(parsed["daily_time"], datetime.time(9, 15, 0))
            self.assertIn("github", parsed["mcp_servers"])
            self.assertIn("keera-agent-mcp", parsed["mcp_servers"])
            self.assertFalse(sync_codex_config_toml(config_path, servers, {"github"}))

    async def test_project_only_server_does_not_delete_unmanaged_entries_in_other_scopes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_a_dir = root / "project-a"
            project_b_dir = root / "project-b"
            project_a_dir.mkdir()
            project_b_dir.mkdir()
            codex_path = root / "codex" / "config.toml"
            codex_path.parent.mkdir(parents=True)
            gemini_path = root / "gemini" / "settings.json"
            gemini_path.parent.mkdir(parents=True)

            (project_a_dir / ".mcp.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "shared-tool": {"command": "node", "args": ["manual.js"]},
                        }
                    }
                ),
                encoding="utf-8",
            )
            codex_path.write_text(
                '[mcp_servers.shared-tool]\ncommand = "node"\nargs = ["manual.js"]\n',
                encoding="utf-8",
            )
            gemini_path.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "shared-tool": {"command": "node", "args": ["manual.js"]},
                        }
                    }
                ),
                encoding="utf-8",
            )

            project_a = await ProjectFactory.new().create(path=str(project_a_dir))
            project_b = await ProjectFactory.new().create(path=str(project_b_dir))
            await McpServerFactory.new().create(
                project_id=project_b.id,
                name="shared-tool",
                command="uvx",
                args=["project-b-tool"],
                enabled=True,
                providers=["claude"],
            )

            writer = ProviderMcpConfigWriter(
                codex_config_path=codex_path,
                gemini_settings_path=gemini_path,
                use_defaults=False,
            )

            project_sync = await McpConfigSyncAction.prepare(
                writer=writer, project_id=project_b.id
            ).handle()
            self.assertEqual(project_sync["codex"], 0)
            self.assertEqual(project_sync["gemini"], 0)
            self.assertEqual(project_sync["projects"], 1)

            await McpConfigSyncAction.prepare(writer=writer).handle()

            project_a_mcp = json.loads((project_a_dir / ".mcp.json").read_text(encoding="utf-8"))
            self.assertEqual(
                project_a_mcp["mcpServers"]["shared-tool"],
                {"command": "node", "args": ["manual.js"]},
            )
            codex_data = tomllib.loads(codex_path.read_text(encoding="utf-8"))
            self.assertIn("shared-tool", codex_data["mcp_servers"])
            gemini_data = json.loads(gemini_path.read_text(encoding="utf-8"))
            self.assertIn("shared-tool", gemini_data["mcpServers"])
            self.assertIsNotNone(project_a.id)
