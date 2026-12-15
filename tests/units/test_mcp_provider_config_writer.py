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
            result = await McpConfigSyncAction.prepare(
                writer=writer, project_id=project.id
            ).handle()
            self.assertEqual(result["projects"], 1)
            self.assertEqual(result["codex"], 1)
            self.assertEqual(result["gemini"], 1)

            project_mcp = json.loads((project_dir / ".mcp.json").read_text(encoding="utf-8"))
            self.assertNotIn("github-sync", project_mcp["mcpServers"])
            self.assertIn("project-postgres", project_mcp["mcpServers"])

            codex_data = tomllib.loads(codex_path.read_text(encoding="utf-8"))
            self.assertIn("github-sync", codex_data["mcp_servers"])
            self.assertNotIn("project-postgres", codex_data["mcp_servers"])

            gemini_data = json.loads(gemini_path.read_text(encoding="utf-8"))
            self.assertIn("github-sync", gemini_data["mcpServers"])
            self.assertNotIn("project-postgres", gemini_data["mcpServers"])
