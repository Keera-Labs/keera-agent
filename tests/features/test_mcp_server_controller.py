from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.settings.constants.mcp import REDACTED_ENV_VALUE
from app.domain.settings.models import McpServer, ProjectMcpOverride
from app.domain.settings.services.mcp_resolution import parse_json_dict
from databases.factories.mcp_server_factory import McpServerFactory
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase


class TestMcpServerController(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.project = await ProjectFactory.new().create()

    async def test_global_store_and_index_stdio_and_http(self):
        stdio_res = await self.post(
            "/api/mcp-servers",
            json={
                "name": "github",
                "transport": "stdio",
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-github"],
                "env": {"GITHUB_TOKEN": "$GITHUB_TOKEN"},
                "providers": ["claude", "codex", "gemini"],
            },
        )
        stdio_res.assert_ok()
        stdio_attrs = stdio_res.json()["data"]["attributes"]
        self.assertEqual(stdio_attrs["name"], "github")
        self.assertEqual(stdio_attrs["transport"], "stdio")
        self.assertEqual(stdio_attrs["command"], "npx")
        self.assertEqual(stdio_attrs["args"], ["-y", "@modelcontextprotocol/server-github"])
        self.assertEqual(stdio_attrs["env"], {"GITHUB_TOKEN": "$GITHUB_TOKEN"})
        self.assertEqual(stdio_attrs["providers"], ["claude", "codex", "gemini"])
        self.assertTrue(stdio_attrs["enabled"])
        self.assertIsNone(stdio_attrs["project_id"])

        http_res = await self.post(
            "/api/mcp-servers",
            json={
                "name": "linear",
                "transport": "http",
                "url": "https://mcp.linear.app/sse",
                "providers": ["claude"],
            },
        )
        http_res.assert_ok()
        http_attrs = http_res.json()["data"]["attributes"]
        self.assertEqual(http_attrs["transport"], "http")
        self.assertEqual(http_attrs["url"], "https://mcp.linear.app/sse")
        self.assertIsNone(http_attrs["command"])
        self.assertEqual(http_attrs["providers"], ["claude"])

        listed = await self.get("/api/mcp-servers")
        listed.assert_ok()
        names = {row["attributes"]["name"] for row in listed.json()["data"]}
        self.assertIn("github", names)
        self.assertIn("linear", names)

    async def test_global_store_validation_and_conflicts(self):
        blank = await self.post(
            "/api/mcp-servers",
            json={"name": "   ", "transport": "stdio", "command": "npx"},
        )
        blank.assert_status(422)

        reserved = await self.post(
            "/api/mcp-servers",
            json={
                "name": "keera-agent-mcp",
                "transport": "http",
                "url": "http://127.0.0.1:4545/mcp",
            },
        )
        reserved.assert_status(422)

        missing_cmd = await self.post(
            "/api/mcp-servers",
            json={"name": "no-cmd", "transport": "stdio"},
        )
        missing_cmd.assert_status(422)

        missing_url = await self.post(
            "/api/mcp-servers",
            json={"name": "no-url", "transport": "http"},
        )
        missing_url.assert_status(422)

        first = await self.post(
            "/api/mcp-servers",
            json={"name": "dup-check", "transport": "stdio", "command": "npx"},
        )
        first.assert_ok()

        duplicate = await self.post(
            "/api/mcp-servers",
            json={"name": "dup-check", "transport": "stdio", "command": "uvx"},
        )
        duplicate.assert_status(409)

    async def test_global_update_and_destroy_cascades_overrides(self):
        server = await McpServerFactory.new().create(
            name="postgres-global",
            command="uvx",
            args=["mcp-server-postgres"],
            providers=["claude", "codex"],
            enabled=True,
        )
        await ProjectMcpOverride.create(
            {
                "project_id": self.project.id,
                "mcp_server_id": server.id,
                "enabled": False,
            }
        )

        updated = await self.patch(
            f"/api/mcp-servers/{server.id}",
            json={"enabled": False, "providers": ["claude"]},
        )
        updated.assert_ok()
        attrs = updated.json()["data"]["attributes"]
        self.assertFalse(attrs["enabled"])
        self.assertEqual(attrs["providers"], ["claude"])

        deleted = await self.delete(f"/api/mcp-servers/{server.id}")
        deleted.assert_no_content()
        self.assertEqual(deleted.content, b"")
        self.assertIsNone(await McpServer.find(server.id))
        remaining_override = await ProjectMcpOverride.where("mcp_server_id", server.id).first()
        self.assertIsNone(remaining_override)

    async def test_project_inheritance_override_and_reset_to_global(self):
        global_server = await McpServerFactory.new().create(
            name="shared-github",
            command="npx",
            args=["@modelcontextprotocol/server-github"],
            enabled=True,
        )

        initial = await self.get(f"/api/projects/{self.project.id}/mcp-servers")
        initial.assert_ok()
        by_name = {row["attributes"]["name"]: row["attributes"] for row in initial.json()["data"]}
        self.assertEqual(by_name["shared-github"]["scope"], "global")
        self.assertTrue(by_name["shared-github"]["effective_enabled"])
        self.assertFalse(by_name["shared-github"]["has_override"])

        overridden = await self.patch(
            f"/api/projects/{self.project.id}/mcp-servers/{global_server.id}",
            json={"enabled": False},
        )
        overridden.assert_ok()
        ov_attrs = overridden.json()["data"]["attributes"]
        self.assertEqual(ov_attrs["scope"], "global")
        self.assertFalse(ov_attrs["effective_enabled"])
        self.assertTrue(ov_attrs["has_override"])
        self.assertFalse(ov_attrs["override_enabled"])

        refreshed_global = await McpServer.find(global_server.id)
        self.assertTrue(bool(refreshed_global.enabled))

        reset = await self.delete(f"/api/projects/{self.project.id}/mcp-servers/{global_server.id}")
        reset.assert_no_content()
        self.assertEqual(reset.content, b"")

        after_reset = await self.get(f"/api/projects/{self.project.id}/mcp-servers")
        by_name_after = {
            row["attributes"]["name"]: row["attributes"] for row in after_reset.json()["data"]
        }
        self.assertTrue(by_name_after["shared-github"]["effective_enabled"])
        self.assertFalse(by_name_after["shared-github"]["has_override"])
        self.assertIsNone(by_name_after["shared-github"]["override_enabled"])

    async def test_project_only_server_isolation_and_summary_counts(self):
        other_project = await ProjectFactory.new().create()
        global_server = await McpServerFactory.new().create(
            name="global-jira",
            command="npx",
            enabled=True,
        )

        created = await self.post(
            f"/api/projects/{self.project.id}/mcp-servers",
            json={
                "name": "local-db",
                "transport": "stdio",
                "command": "uvx",
                "args": ["mcp-server-postgres"],
                "providers": ["claude"],
            },
        )
        created.assert_ok()
        server_id = created.json()["data"]["id"]
        self.assertEqual(created.json()["data"]["attributes"]["scope"], "project")

        await self.patch(
            f"/api/projects/{self.project.id}/mcp-servers/{global_server.id}",
            json={"enabled": False},
        )

        global_list = await self.get("/api/mcp-servers")
        global_names = {row["attributes"]["name"] for row in global_list.json()["data"]}
        self.assertNotIn("local-db", global_names)

        other_list = await self.get(f"/api/projects/{other_project.id}/mcp-servers")
        other_names = {row["attributes"]["name"] for row in other_list.json()["data"]}
        self.assertNotIn("local-db", other_names)

        summary = await self.get("/api/settings/summary")
        summary.assert_ok()
        by_id = {entry["project_id"]: entry for entry in summary.json()["data"]["projects"]}
        self.assertEqual(by_id[self.project.id]["sections"]["mcp"], 2)
        self.assertEqual(by_id[other_project.id]["sections"]["mcp"], 0)

        deleted = await self.delete(f"/api/projects/{self.project.id}/mcp-servers/{server_id}")
        deleted.assert_no_content()
        self.assertEqual(deleted.content, b"")
        self.assertIsNone(await McpServer.find(server_id))

    async def test_env_secrets_are_redacted_in_responses_and_preserved_on_patch(self):
        created = await self.post(
            "/api/mcp-servers",
            json={
                "name": "secret-server",
                "transport": "stdio",
                "command": "npx",
                "args": ["-y", "server-secret"],
                "env": {
                    "API_KEY": "sk-super-secret",
                    "TOKEN_REF": "$GITHUB_TOKEN",
                },
            },
        )
        created.assert_ok()
        server_id = created.json()["data"]["id"]
        self.assertEqual(
            created.json()["data"]["attributes"]["env"],
            {
                "API_KEY": REDACTED_ENV_VALUE,
                "TOKEN_REF": "$GITHUB_TOKEN",
            },
        )

        global_listed = await self.get("/api/mcp-servers")
        global_listed.assert_ok()
        global_row = next(
            row for row in global_listed.json()["data"] if int(row["id"]) == int(server_id)
        )
        self.assertEqual(global_row["attributes"]["env"]["API_KEY"], REDACTED_ENV_VALUE)
        self.assertEqual(global_row["attributes"]["env"]["TOKEN_REF"], "$GITHUB_TOKEN")

        project_listed = await self.get(f"/api/projects/{self.project.id}/mcp-servers")
        project_listed.assert_ok()
        project_row = next(
            row for row in project_listed.json()["data"] if int(row["id"]) == int(server_id)
        )
        self.assertEqual(project_row["attributes"]["env"]["API_KEY"], REDACTED_ENV_VALUE)

        stored = await McpServer.find(server_id)
        self.assertEqual(parse_json_dict(stored.env)["API_KEY"], "sk-super-secret")

        toggle_res = await self.patch(
            f"/api/mcp-servers/{server_id}",
            json={"enabled": False},
        )
        toggle_res.assert_ok()
        self.assertEqual(
            toggle_res.json()["data"]["attributes"]["env"]["API_KEY"], REDACTED_ENV_VALUE
        )
        stored_after_toggle = await McpServer.find(server_id)
        self.assertEqual(parse_json_dict(stored_after_toggle.env)["API_KEY"], "sk-super-secret")

        preserve_res = await self.patch(
            f"/api/mcp-servers/{server_id}",
            json={
                "env": {
                    "API_KEY": REDACTED_ENV_VALUE,
                    "NEW_SECRET": "fresh-value",
                }
            },
        )
        preserve_res.assert_ok()
        self.assertEqual(
            preserve_res.json()["data"]["attributes"]["env"],
            {
                "API_KEY": REDACTED_ENV_VALUE,
                "NEW_SECRET": REDACTED_ENV_VALUE,
            },
        )
        stored_after_preserve = await McpServer.find(server_id)
        self.assertEqual(
            parse_json_dict(stored_after_preserve.env),
            {
                "API_KEY": "sk-super-secret",
                "NEW_SECRET": "fresh-value",
            },
        )

        rotate_res = await self.patch(
            f"/api/mcp-servers/{server_id}",
            json={"env": {"API_KEY": "sk-rotated"}},
        )
        rotate_res.assert_ok()
        self.assertEqual(
            rotate_res.json()["data"]["attributes"]["env"],
            {"API_KEY": REDACTED_ENV_VALUE},
        )
        stored_after_rotate = await McpServer.find(server_id)
        self.assertEqual(parse_json_dict(stored_after_rotate.env), {"API_KEY": "sk-rotated"})

    async def test_validation_rejects_unsafe_url_command_args_name_and_env_keys(self):
        invalid_payloads = [
            {"name": "KEERA", "transport": "stdio", "command": "npx"},
            {"name": "Keera-Agent-Mcp", "transport": "stdio", "command": "npx"},
            {"name": "bad\nname", "transport": "stdio", "command": "npx"},
            {"name": "bad\x00name", "transport": "stdio", "command": "npx"},
            {"name": "bad-cmd-space", "transport": "stdio", "command": "npx --yes"},
            {"name": "bad-cmd-newline", "transport": "stdio", "command": "npx\nrm"},
            {"name": "bad-cmd-null", "transport": "stdio", "command": "npx\x00"},
            {"name": "bad-arg-newline", "transport": "stdio", "command": "npx", "args": ["a\nb"]},
            {"name": "bad-arg-null", "transport": "stdio", "command": "npx", "args": ["a\x00b"]},
            {"name": "bad-url-js", "transport": "http", "url": "javascript:alert(1)"},
            {"name": "bad-url-file", "transport": "http", "url": "file:///etc/passwd"},
            {"name": "bad-url-malformed", "transport": "http", "url": "not-a-url"},
            {"name": "bad-url-no-host", "transport": "http", "url": "https://"},
            {"name": "bad-url-space", "transport": "http", "url": "https://example.com/a b"},
            {"name": "bad-url-newline", "transport": "http", "url": "https://example.com\n"},
            {"name": "bad-env-empty", "transport": "stdio", "command": "npx", "env": {"": "v"}},
            {
                "name": "bad-env-eq",
                "transport": "stdio",
                "command": "npx",
                "env": {"BAD=KEY": "v"},
            },
            {
                "name": "bad-env-ctrl",
                "transport": "stdio",
                "command": "npx",
                "env": {"BAD\nKEY": "v"},
            },
            {
                "name": "bad-env-val-null",
                "transport": "stdio",
                "command": "npx",
                "env": {"GOOD_KEY": "val\x00"},
            },
        ]

        for payload in invalid_payloads:
            res = await self.post("/api/mcp-servers", json=payload)
            res.assert_status(422)

    async def test_patch_rejects_explicit_null_on_non_nullable_fields(self):
        global_server = await McpServerFactory.new().create(
            name="null-check-global",
            command="npx",
            args=["-y", "pkg"],
            providers=["claude", "codex"],
            enabled=True,
        )
        project_server = await McpServerFactory.new().create(
            project_id=self.project.id,
            name="null-check-project",
            command="uvx",
            args=["pkg"],
            providers=["claude"],
            enabled=True,
        )

        for field in ("name", "transport", "source", "enabled", "providers", "args", "env"):
            res = await self.patch(f"/api/mcp-servers/{global_server.id}", json={field: None})
            res.assert_status(422)

            proj_res = await self.patch(
                f"/api/projects/{self.project.id}/mcp-servers/{project_server.id}",
                json={field: None},
            )
            proj_res.assert_status(422)

        refreshed = await McpServer.find(global_server.id)
        self.assertEqual(refreshed.name, "null-check-global")
        self.assertEqual(refreshed.transport, "stdio")
        self.assertTrue(bool(refreshed.enabled))

    async def test_cross_scope_name_collision_rejected_with_409(self):
        other_project = await ProjectFactory.new().create()

        await McpServerFactory.new().create(
            name="global-shared",
            command="npx",
            enabled=True,
        )
        project_collision = await self.post(
            f"/api/projects/{self.project.id}/mcp-servers",
            json={"name": "global-shared", "transport": "stdio", "command": "uvx"},
        )
        project_collision.assert_status(409)

        project_created = await self.post(
            f"/api/projects/{self.project.id}/mcp-servers",
            json={"name": "proj-unique", "transport": "stdio", "command": "uvx"},
        )
        project_created.assert_ok()
        project_server_id = project_created.json()["data"]["id"]

        project_rename_collision = await self.patch(
            f"/api/projects/{self.project.id}/mcp-servers/{project_server_id}",
            json={"name": "global-shared"},
        )
        project_rename_collision.assert_status(409)

        global_collision = await self.post(
            "/api/mcp-servers",
            json={"name": "proj-unique", "transport": "stdio", "command": "npx"},
        )
        global_collision.assert_status(409)

        other_global = await McpServerFactory.new().create(
            name="rename-me-global",
            command="npx",
            enabled=True,
        )
        global_rename_collision = await self.patch(
            f"/api/mcp-servers/{other_global.id}",
            json={"name": "proj-unique"},
        )
        global_rename_collision.assert_status(409)

        other_project_same_name = await self.post(
            f"/api/projects/{other_project.id}/mcp-servers",
            json={"name": "proj-unique", "transport": "stdio", "command": "uvx"},
        )
        other_project_same_name.assert_ok()
