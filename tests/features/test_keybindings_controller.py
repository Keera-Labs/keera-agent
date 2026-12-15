import json

from app.domain.settings.constants.keybindings import (
    KEYBINDING_DEFAULTS,
    KEYBINDINGS_SETTINGS_KEY,
)
from app.models.GlobalSettings import GlobalSettings
from tests.test_case import TestCase

URL = "/api/settings/keybindings"


class TestKeybindingsController(TestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).delete()

    async def asyncTearDown(self):
        await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).delete()
        await super().asyncTearDown()

    async def test_show_returns_empty_overrides_by_default(self):
        response = await self.get(URL)

        response.assert_ok()
        self.assertEqual(response.json(), {"data": {"overrides": {}}})

    async def test_update_persists_only_non_default_overrides(self):
        response = await self.patch(
            URL,
            json={
                "overrides": {
                    "term": "⌃ ⇧ `",
                    "palette": "⌘ K",
                    "files": "⌘ o",
                }
            },
        )

        response.assert_ok()
        self.assertEqual(
            response.json(),
            {"data": {"overrides": {"term": "⌃ ⇧ `", "files": "⌘ O"}}},
        )
        row = await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first()
        self.assertIsNotNone(row)
        self.assertEqual(json.loads(row.value), {"term": "⌃ ⇧ `", "files": "⌘ O"})
        fetched = await self.get(URL)
        fetched.assert_ok()
        self.assertEqual(
            fetched.json(),
            {"data": {"overrides": {"term": "⌃ ⇧ `", "files": "⌘ O"}}},
        )

    async def test_update_with_empty_overrides_removes_row(self):
        await self.patch(URL, json={"overrides": {"term": "⌃ ⇧ `"}})
        self.assertIsNotNone(await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first())

        response = await self.patch(URL, json={"overrides": {}})

        response.assert_ok()
        self.assertEqual(response.json(), {"data": {"overrides": {}}})
        self.assertIsNone(await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first())

    async def test_update_rejects_unknown_action_id(self):
        response = await self.patch(URL, json={"overrides": {"notAnAction": "⌘ K"}})

        response.assert_status(422)
        body = response.json()
        self.assertIn("Unknown keybinding action 'notAnAction'", body["error"])
        self.assertEqual(body["errors"], {"error": body["error"]})

    async def test_update_rejects_invalid_keybinding_formats(self):
        invalid_bindings = [
            "",
            "   ",
            "⌘",
            "⌃ ⌃ K",
            "⌘ Escape",
            "⌘ ⌘ K",
            "Ctrl+K",
            "⌘ SuperKey",
            "F25",
            "⌘ " + "A" * 64,
        ]
        for binding in invalid_bindings:
            response = await self.patch(URL, json={"overrides": {"palette": binding}})
            response.assert_status(422)
            body = response.json()
            self.assertIn("Invalid keybinding", body["error"])
            self.assertEqual(body["errors"], {"error": body["error"]})

    async def test_update_rejects_null_missing_or_unknown_top_level_fields(self):
        for payload in (
            {"overrides": None},
            {},
            {"overrides": {}, "extra_field": True},
            {"overrides": {"palette": None}},
            {"overrides": {"palette": 123}},
        ):
            response = await self.patch(URL, json=payload)
            response.assert_status(422)

    async def test_show_ignores_corrupt_or_default_entries_in_storage(self):
        await GlobalSettings.create(
            {
                "key": KEYBINDINGS_SETTINGS_KEY,
                "value": json.dumps(
                    {
                        "term": "⌃ ⇧ `",
                        "palette": "⌘ K",
                        "unknownAction": "⌘ Z",
                        "files": "not-valid-key",
                    }
                ),
            }
        )

        response = await self.get(URL)
        response.assert_ok()
        self.assertEqual(response.json(), {"data": {"overrides": {"term": "⌃ ⇧ `"}}})

    async def test_show_falls_back_to_empty_on_invalid_json(self):
        await GlobalSettings.create({"key": KEYBINDINGS_SETTINGS_KEY, "value": "not-json"})

        response = await self.get(URL)
        response.assert_ok()
        self.assertEqual(response.json(), {"data": {"overrides": {}}})

    async def test_empty_global_settings_writes_no_rows_and_catalog_has_all_24_actions(self):
        self.assertEqual(len(KEYBINDING_DEFAULTS), 24)
        self.assertIsNone(await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first())

        response = await self.get(URL)

        response.assert_ok()
        self.assertEqual(response.json(), {"data": {"overrides": {}}})
        self.assertIsNone(await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first())
