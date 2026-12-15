import tempfile
from pathlib import Path

from fastapi_startkit.application import app as container

from app.domain.plugins.models.project_plugin import ProjectPlugin
from app.models.Plugin import Plugin as PluginModel
from app.models.Project import Project
from app.plugins.loader import sync_active
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase

CUSTOM_PLUGIN_SOURCE = """
from app.plugins.base import Plugin


class SampleCustomPlugin(Plugin):
    slug = "sample-custom"
    name = "Sample Custom"
    description = "A custom test plugin."
    version = "1.2.3"

    def config_schema(self):
        return [
            {
                "key": "endpoint",
                "label": "Endpoint",
                "type": "string",
                "default": "",
            }
        ]
"""


class TestProjectPluginController(TestCase):
    async def asyncTearDown(self):
        registry = container().make("plugins")
        if registry.get("sample-custom") is not None:
            await self.post("/api/plugins/sample-custom/uninstall")
        await self.post("/api/plugins/jira/deactivate")
        await ProjectPlugin.where("plugin_slug", "jira").delete()
        await ProjectPlugin.where("plugin_slug", "sample-custom").delete()
        await super().asyncTearDown()

    async def _tools_list(self, headers: dict | None = None) -> set[str]:
        response = await self.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers=headers or {},
        )
        tools = response.json()["result"]["tools"]
        return {tool["name"] for tool in tools}

    async def test_register_toggle_and_uninstall_custom_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp) / "sample_custom"
            plugin_dir.mkdir()
            (plugin_dir / "provider.py").write_text(CUSTOM_PLUGIN_SOURCE, encoding="utf-8")

            created = await self.post("/api/plugins", json={"path": str(plugin_dir)})
            created.assert_ok()
            payload = created.json()["data"]
            self.assertEqual(payload["slug"], "sample-custom")
            self.assertEqual(payload["source"], "custom")
            self.assertFalse(payload["active"])
            self.assertEqual(len(payload["config_schema"]), 1)

            duplicate = await self.post("/api/plugins", json={"path": str(plugin_dir)})
            duplicate.assert_status(409)

            activated = await self.post("/api/plugins/sample-custom/activate")
            activated.assert_ok()
            self.assertTrue(activated.json()["data"]["active"])

            registry = container().make("plugins")
            registry.unregister("sample-custom")
            await sync_active(registry)
            self.assertIsNotNone(registry.get("sample-custom"))
            self.assertTrue(registry.is_active("sample-custom"))

            removed = await self.post("/api/plugins/sample-custom/uninstall")
            removed.assert_ok()
            self.assertIsNone(registry.get("sample-custom"))
            self.assertIsNone(await PluginModel.where("slug", "sample-custom").first())

    async def test_register_custom_plugin_rejects_invalid_paths(self):
        bad_traversal = await self.post("/api/plugins", json={"path": "/tmp/../etc"})
        bad_traversal.assert_status(422)

        bad_system = await self.post("/api/plugins", json={"path": "/etc"})
        bad_system.assert_status(422)
        self.assertIn("system directory", bad_system.json()["error"])

        bad_missing = await self.post("/api/plugins", json={"path": "/nonexistent/plugin/dir"})
        bad_missing.assert_status(422)

    async def test_register_custom_plugin_with_failing_init_returns_422(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp) / "broken_init"
            plugin_dir.mkdir()
            (plugin_dir / "provider.py").write_text(
                "from app.plugins.base import Plugin\n"
                "class BrokenInitPlugin(Plugin):\n"
                "    slug = 'broken-init'\n"
                "    name = 'Broken Init'\n"
                "    def __init__(self):\n"
                "        raise RuntimeError('boom')\n",
                encoding="utf-8",
            )

            response = await self.post("/api/plugins", json={"path": str(plugin_dir)})
            response.assert_status(422)
            self.assertEqual(response.json()["error"], "Failed to instantiate plugin class.")

    async def test_sync_active_guards_custom_plugin_boot_failures(self):
        registry = container().make("plugins")
        original_jira = registry.get("jira")

        with tempfile.TemporaryDirectory() as tmp:
            hijack_dir = Path(tmp) / "hijack"
            hijack_dir.mkdir()
            (hijack_dir / "provider.py").write_text(
                "from app.plugins.base import Plugin\n"
                "class FakeJira(Plugin):\n"
                "    slug = 'jira'\n"
                "    name = 'Fake Jira'\n",
                encoding="utf-8",
            )

            broken_init_dir = Path(tmp) / "broken_init"
            broken_init_dir.mkdir()
            (broken_init_dir / "provider.py").write_text(
                "from app.plugins.base import Plugin\n"
                "class BrokenInit(Plugin):\n"
                "    slug = 'broken-init-boot'\n"
                "    name = 'Broken Init'\n"
                "    def __init__(self):\n"
                "        raise RuntimeError('init failed')\n",
                encoding="utf-8",
            )

            broken_activate_dir = Path(tmp) / "broken_activate"
            broken_activate_dir.mkdir()
            (broken_activate_dir / "provider.py").write_text(
                "from app.plugins.base import Plugin\n"
                "class BrokenActivate(Plugin):\n"
                "    slug = 'broken-activate-boot'\n"
                "    name = 'Broken Activate'\n"
                "    def routers(self):\n"
                "        raise RuntimeError('routers failed')\n",
                encoding="utf-8",
            )

            await PluginModel.create(
                {
                    "slug": "custom-hijack",
                    "name": "Hijack",
                    "path": str(hijack_dir),
                    "source": "custom",
                    "active": True,
                }
            )
            await PluginModel.create(
                {
                    "slug": "broken-init-boot",
                    "name": "Broken Init",
                    "path": str(broken_init_dir),
                    "source": "custom",
                    "active": True,
                }
            )
            await PluginModel.create(
                {
                    "slug": "broken-activate-boot",
                    "name": "Broken Activate",
                    "path": str(broken_activate_dir),
                    "source": "custom",
                    "active": True,
                }
            )

            try:
                await sync_active(registry)

                self.assertIs(registry.get("jira"), original_jira)
                self.assertIsNone(registry.get("custom-hijack"))
                self.assertIsNone(registry.get("broken-init-boot"))
                self.assertIsNotNone(registry.get("broken-activate-boot"))
                self.assertFalse(registry.is_active("broken-activate-boot"))
            finally:
                registry.unregister("broken-activate-boot")
                await PluginModel.where("slug", "custom-hijack").delete()
                await PluginModel.where("slug", "broken-init-boot").delete()
                await PluginModel.where("slug", "broken-activate-boot").delete()

    async def test_project_plugin_inheritance_override_config_and_reset(self):
        project = await ProjectFactory.new().create()
        try:
            await self.post("/api/plugins/jira/activate")

            initial = await self.get(f"/api/projects/{project.id}/plugins")
            initial.assert_ok()
            by_slug = {item["slug"]: item for item in initial.json()["data"]}
            self.assertIn("jira", by_slug)
            self.assertTrue(by_slug["jira"]["global_active"])
            self.assertIsNone(by_slug["jira"]["enabled"])
            self.assertTrue(by_slug["jira"]["effective_enabled"])
            self.assertEqual(by_slug["jira"]["config"], {})
            self.assertEqual(len(by_slug["jira"]["config_schema"]), 2)

            patched_cfg = await self.patch(
                f"/api/projects/{project.id}/plugins/jira",
                json={"config": {"project_key": "SAL", "sync_tasks": True}},
            )
            patched_cfg.assert_ok()
            self.assertIsNone(patched_cfg.json()["data"]["enabled"])
            self.assertEqual(
                patched_cfg.json()["data"]["config"],
                {"project_key": "SAL", "sync_tasks": True},
            )

            patched_off = await self.patch(
                f"/api/projects/{project.id}/plugins/jira",
                json={"enabled": False},
            )
            patched_off.assert_ok()
            self.assertFalse(patched_off.json()["data"]["enabled"])
            self.assertFalse(patched_off.json()["data"]["effective_enabled"])
            self.assertEqual(
                patched_off.json()["data"]["config"],
                {"project_key": "SAL", "sync_tasks": True},
            )

            summary = await self.get("/api/settings/summary")
            summary.assert_ok()
            project_summary = next(
                item
                for item in summary.json()["data"]["projects"]
                if item["project_id"] == project.id
            )
            self.assertEqual(project_summary["sections"]["plugins"], 1)

            reset = await self.delete(f"/api/projects/{project.id}/plugins/jira")
            reset.assert_status(204)

            after_reset = await self.get(f"/api/projects/{project.id}/plugins")
            after_reset.assert_ok()
            jira_after = next(item for item in after_reset.json()["data"] if item["slug"] == "jira")
            self.assertIsNone(jira_after["enabled"])
            self.assertTrue(jira_after["effective_enabled"])
            self.assertEqual(jira_after["config"], {})

            summary_after = await self.get("/api/settings/summary")
            project_summary_after = next(
                item
                for item in summary_after.json()["data"]["projects"]
                if item["project_id"] == project.id
            )
            self.assertEqual(project_summary_after["sections"]["plugins"], 0)
        finally:
            await ProjectPlugin.where("project_id", project.id).delete()
            await Project.where("id", project.id).delete()

    async def test_mcp_tools_hidden_when_disabled_for_project(self):
        project_a = await ProjectFactory.new().create(path="/tmp/keera-plugin-test-a")
        project_b = await ProjectFactory.new().create(path="/tmp/keera-plugin-test-b")
        try:
            await self.post("/api/plugins/jira/activate")

            self.assertIn("jira_search", await self._tools_list({"X-Project-Path": project_a.path}))
            self.assertIn("jira_search", await self._tools_list({"X-Project-Path": project_b.path}))

            disable = await self.patch(
                f"/api/projects/{project_a.id}/plugins/jira",
                json={"enabled": False},
            )
            disable.assert_ok()

            self.assertNotIn(
                "jira_search", await self._tools_list({"X-Project-Path": project_a.path})
            )
            self.assertIn("jira_search", await self._tools_list({"X-Project-Path": project_b.path}))
            self.assertIn("jira_search", await self._tools_list())

            await self.delete(f"/api/projects/{project_a.id}/plugins/jira")
            self.assertIn("jira_search", await self._tools_list({"X-Project-Path": project_a.path}))

            await self.post("/api/plugins/jira/deactivate")
            self.assertNotIn(
                "jira_search", await self._tools_list({"X-Project-Path": project_a.path})
            )

            enable = await self.patch(
                f"/api/projects/{project_a.id}/plugins/jira",
                json={"enabled": True},
            )
            enable.assert_ok()
            self.assertIn("jira_search", await self._tools_list({"X-Project-Path": project_a.path}))
            self.assertNotIn(
                "jira_search", await self._tools_list({"X-Project-Path": project_b.path})
            )
        finally:
            await ProjectPlugin.where("project_id", project_a.id).delete()
            await ProjectPlugin.where("project_id", project_b.id).delete()
            await Project.where("id", project_a.id).delete()
            await Project.where("id", project_b.id).delete()

    async def test_unknown_project_or_plugin_returns_404(self):
        missing_project = await self.get("/api/projects/999999/plugins")
        missing_project.assert_status(404)

        project = await ProjectFactory.new().create()
        try:
            missing_plugin = await self.patch(
                f"/api/projects/{project.id}/plugins/ghost",
                json={"enabled": False},
            )
            missing_plugin.assert_status(404)
        finally:
            await Project.where("id", project.id).delete()
