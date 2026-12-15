import importlib

from app.constant.templates import AGENT_TEMPLATES
from app.domain.settings.constants.keybindings import (
    KEYBINDING_DEFAULTS,
    KEYBINDINGS_SETTINGS_KEY,
)
from app.domain.workflows.models.workflow import Workflow
from app.models.AgentTemplate import AgentTemplate
from app.models.GlobalSettings import GlobalSettings
from tests.test_case import TestCase


class TestSettingsDefaultMigrations(TestCase):
    async def test_seed_builtin_workflows_migration_is_idempotent_and_preserves_edits(self):
        module = importlib.import_module(
            "databases.migrations.2026_12_15_120700_seed_builtin_workflows"
        )
        migration = module.SeedBuiltinWorkflows(connection=None, schema=None)

        await migration.up()
        await migration.up()

        workflows = await Workflow.where("is_builtin", True).get()
        by_slug = {w.slug: w for w in workflows}
        self.assertEqual(set(by_slug.keys()), {"full", "quick", "direct"})
        self.assertEqual(by_slug["full"].name, "Full review")
        self.assertTrue(bool(by_slug["full"].is_default))
        self.assertEqual(by_slug["quick"].name, "Quick")
        self.assertEqual(by_slug["direct"].name, "Direct")

        original_description = by_slug["quick"].description
        try:
            await Workflow.where("id", by_slug["quick"].id).update({"description": "Edited quick"})
            await migration.up()
            refreshed = await Workflow.find(by_slug["quick"].id)
            self.assertEqual(refreshed.description, "Edited quick")
        finally:
            await Workflow.where("id", by_slug["quick"].id).update(
                {"description": original_description}
            )

    async def test_seed_builtin_agent_templates_migration_is_idempotent_with_complexity(self):
        module = importlib.import_module(
            "databases.migrations.2026_12_15_120800_seed_builtin_agent_templates"
        )
        migration = module.SeedBuiltinAgentTemplates(connection=None, schema=None)

        await migration.up()
        await migration.up()

        expected_names = {tpl.name for tpl in AGENT_TEMPLATES}
        templates = await AgentTemplate.where("is_builtin", True).where_null("project_id").get()
        by_name = {t.name: t for t in templates}
        self.assertTrue(expected_names.issubset(by_name.keys()))

        for tpl in AGENT_TEMPLATES:
            self.assertEqual(by_name[tpl.name].complexity, tpl.complexity)

        pm = by_name["PM"]
        original_complexity = pm.complexity
        try:
            await AgentTemplate.where("id", pm.id).update({"complexity": "high"})
            await migration.up()
            refreshed = await AgentTemplate.find(pm.id)
            self.assertEqual(refreshed.complexity, "high")
        finally:
            await AgentTemplate.where("id", pm.id).update({"complexity": original_complexity})

    async def test_fresh_db_settings_endpoints_return_defaults(self):
        await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).delete()

        general_resp = await self.get("/api/settings/general")
        general_resp.assert_ok()

        terminal_resp = await self.get("/api/settings/terminal")
        terminal_resp.assert_ok()

        editor_resp = await self.get("/api/settings/editor")
        editor_resp.assert_ok()

        appearance_resp = await self.get("/api/settings/appearance")
        appearance_resp.assert_ok()

        keybindings_resp = await self.get("/api/settings/keybindings")
        keybindings_resp.assert_ok()
        self.assertEqual(keybindings_resp.json(), {"data": {"overrides": {}}})
        self.assertEqual(len(KEYBINDING_DEFAULTS), 24)
        self.assertIsNone(await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first())

        mcp_resp = await self.get("/api/mcp-servers")
        mcp_resp.assert_ok()
        self.assertIsInstance(mcp_resp.json()["data"], list)

        workflows_resp = await self.get("/api/workflows")
        workflows_resp.assert_ok()
        slugs = {row["attributes"]["slug"] for row in workflows_resp.json()["data"]}
        self.assertTrue({"full", "quick", "direct"}.issubset(slugs))

        templates_resp = await self.get("/api/agent-templates")
        templates_resp.assert_ok()
        names = {row["name"] for row in templates_resp.json()}
        self.assertTrue({tpl.name for tpl in AGENT_TEMPLATES}.issubset(names))
