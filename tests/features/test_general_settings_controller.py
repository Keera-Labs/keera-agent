from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.settings.constants.general_settings import (
    DEFAULT_GENERAL_SETTINGS,
    EXPORTABLE_SETTINGS_KEYS,
)
from app.domain.settings.services.global_settings_service import write_global_setting
from app.models.GlobalSettings import GlobalSettings
from tests.test_case import TestCase


class TestGeneralSettingsController(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        rows = await GlobalSettings.all()
        for row in rows:
            await GlobalSettings.where("key", row.key).delete()

    async def test_show_returns_defaults_when_unset(self):
        response = await self.get("/api/settings/general")
        response.assert_ok()

        data = response.json()["data"]
        for key, expected in DEFAULT_GENERAL_SETTINGS.items():
            self.assertEqual(data[key], expected)
        self.assertIn("app_version", data)

    async def test_update_persists_partial_patch_and_notify_on(self):
        response = await self.patch(
            "/api/settings/general",
            json={
                "on_launch": "inbox",
                "restore_sessions": False,
                "max_agents_running": 5,
                "on_agent_question": "continue_30m",
                "idle_stop_minutes": "15",
                "notify_on": {"pr_ready": True, "task_done": False},
                "notification_sound": False,
                "projects_folder": "~/projects",
                "default_base_branch": "develop",
                "auto_clean_worktrees": False,
            },
        )
        response.assert_ok()

        data = response.json()["data"]
        self.assertEqual(data["on_launch"], "inbox")
        self.assertFalse(data["restore_sessions"])
        self.assertEqual(data["max_agents_running"], 5)
        self.assertEqual(data["on_agent_question"], "continue_30m")
        self.assertEqual(data["idle_stop_minutes"], "15")
        self.assertEqual(
            data["notify_on"],
            {
                "agent_asks": True,
                "task_done": False,
                "task_failed": True,
                "pr_ready": True,
            },
        )
        self.assertFalse(data["notification_sound"])
        self.assertEqual(data["projects_folder"], "~/projects")
        self.assertEqual(data["default_base_branch"], "develop")
        self.assertFalse(data["auto_clean_worktrees"])

        reloaded = await self.get("/api/settings/general")
        reloaded.assert_ok()
        self.assertEqual(reloaded.json()["data"]["on_launch"], "inbox")
        self.assertEqual(reloaded.json()["data"]["default_base_branch"], "develop")

    async def test_update_rejects_invalid_values(self):
        bad_launch = await self.patch("/api/settings/general", json={"on_launch": "unknown"})
        bad_launch.assert_status(422)

        bad_folder = await self.patch("/api/settings/general", json={"projects_folder": "   "})
        bad_folder.assert_status(422)

        bad_max = await self.patch("/api/settings/general", json={"max_agents_running": 0})
        bad_max.assert_status(422)

    async def test_export_import_and_reset_roundtrip(self):
        patch_res = await self.patch(
            "/api/settings/general",
            json={"on_launch": "tasks", "projects_folder": "~/work", "default_base_branch": "dev"},
        )
        patch_res.assert_ok()

        export_res = await self.get("/api/settings/export")
        export_res.assert_ok()
        exported = export_res.json()["data"]
        self.assertEqual(exported["version"], 1)
        self.assertIn("exported_at", exported)
        self.assertEqual(exported["settings"]["general"]["on_launch"], "tasks")
        self.assertEqual(exported["settings"]["general"]["default_base_branch"], "dev")

        reset_res = await self.post("/api/settings/reset", json={})
        reset_res.assert_ok()
        self.assertEqual(
            reset_res.json()["data"]["general"]["on_launch"],
            DEFAULT_GENERAL_SETTINGS["on_launch"],
        )
        self.assertEqual(
            reset_res.json()["data"]["general"]["default_base_branch"],
            DEFAULT_GENERAL_SETTINGS["default_base_branch"],
        )

        import_res = await self.post(
            "/api/settings/import", json={"settings": exported["settings"]}
        )
        import_res.assert_ok()
        imported = import_res.json()["data"]
        self.assertIn("general", imported["imported_keys"])
        self.assertEqual(imported["general"]["on_launch"], "tasks")
        self.assertEqual(imported["general"]["projects_folder"], "~/work")
        self.assertEqual(imported["general"]["default_base_branch"], "dev")

    async def test_import_rejects_empty_or_invalid_general_payload(self):
        empty_res = await self.post("/api/settings/import", json={"settings": {}})
        empty_res.assert_status(422)

        invalid_res = await self.post(
            "/api/settings/import",
            json={"settings": {"general": {"on_launch": "invalid"}}},
        )
        invalid_res.assert_status(422)

    async def test_update_rejects_explicit_null_values(self):
        seed = await self.patch(
            "/api/settings/general",
            json={"on_launch": "inbox", "notify_on": {"pr_ready": True}},
        )
        seed.assert_ok()

        null_field = await self.patch("/api/settings/general", json={"on_launch": None})
        null_field.assert_status(422)

        null_notify = await self.patch("/api/settings/general", json={"notify_on": None})
        null_notify.assert_status(422)

        null_nested = await self.patch(
            "/api/settings/general",
            json={"notify_on": {"pr_ready": None}},
        )
        null_nested.assert_status(422)

        current = (await self.get("/api/settings/general")).json()["data"]
        self.assertEqual(current["on_launch"], "inbox")
        self.assertTrue(current["notify_on"]["pr_ready"])

    async def test_import_rejects_disallowed_keys_and_preserves_unrelated_rows(self):
        await write_global_setting("default_provider", "claude")

        unrelated_res = await self.post(
            "/api/settings/import",
            json={
                "settings": {
                    "general": {"on_launch": "tasks"},
                    "default_provider": "codex",
                }
            },
        )
        unrelated_res.assert_status(422)

        unknown_res = await self.post(
            "/api/settings/import",
            json={"settings": {"unknown_section": {"foo": "bar"}}},
        )
        unknown_res.assert_status(422)

        provider_row = await GlobalSettings.where("key", "default_provider").first()
        self.assertIsNotNone(provider_row)
        self.assertEqual(provider_row.value, "claude")
        self.assertIsNone(await GlobalSettings.where("key", "unknown_section").first())

    async def test_export_scopes_to_allowlisted_keys(self):
        await write_global_setting("default_provider", "claude")
        await write_global_setting("appearance", {"theme": "dark"})

        export_res = await self.get("/api/settings/export")
        export_res.assert_ok()
        exported_settings = export_res.json()["data"]["settings"]
        self.assertEqual(set(exported_settings.keys()), set(EXPORTABLE_SETTINGS_KEYS))
        self.assertNotIn("default_provider", exported_settings)
        self.assertNotIn("appearance", exported_settings)

    async def test_reset_only_clears_general_settings_and_preserves_unrelated_rows(self):
        await write_global_setting("default_provider", "claude")
        await write_global_setting("appearance", {"theme": "dark"})
        patch_res = await self.patch("/api/settings/general", json={"on_launch": "tasks"})
        patch_res.assert_ok()

        reset_res = await self.post("/api/settings/reset", json={})
        reset_res.assert_ok()
        self.assertEqual(
            reset_res.json()["data"]["general"]["on_launch"],
            DEFAULT_GENERAL_SETTINGS["on_launch"],
        )

        provider_row = await GlobalSettings.where("key", "default_provider").first()
        appearance_row = await GlobalSettings.where("key", "appearance").first()
        self.assertIsNotNone(provider_row)
        self.assertEqual(provider_row.value, "claude")
        self.assertIsNotNone(appearance_row)
        self.assertEqual(appearance_row.value, '{"theme": "dark"}')
