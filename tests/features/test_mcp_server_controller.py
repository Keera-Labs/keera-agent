from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.settings.models import McpServer, ProjectMcpOverride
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
        self.assertIsNone(await McpServer.find(server_id))
