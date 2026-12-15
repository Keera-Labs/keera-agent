import json

from app.models.GlobalSettings import GlobalSettings
from tests.test_case import TestCase

URL = "/api/settings/editor"
DEFAULTS = {
    "hide_hidden": False,
    "hide_ignored": False,
    "hidden_patterns": [],
    "open_with": "keera",
    "open_worktree": True,
    "diff_view": "side",
    "diff_compare": "base",
    "diff_context": "3",
    "diff_hide_whitespace": False,
    "word_wrap": "diffs",
    "tab_size": "detect",
    "show_line_numbers": True,
    "show_indent_guides": True,
    "show_whitespace": False,
    "show_minimap": False,
    "theme": "system",
    "syntax_theme": "keera-light",
    "format_on_save": True,
    "auto_save": "delay",
    "send_to_agent_shortcut": "⌘L",
    "send_to_agent_target": "worktree",
    "send_include_path": True,
}


def _attrs(response) -> dict:
    return response.json()["data"]["attributes"]


class TestEditorSettingsController(TestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await GlobalSettings.where("key", "editor").delete()

    async def asyncTearDown(self):
        await GlobalSettings.where("key", "editor").delete()
        await super().asyncTearDown()

    async def test_show_returns_defaults_when_nothing_saved(self):
        response = await self.get(URL)

        response.assert_ok()
        self.assertEqual(response.json()["data"]["type"], "editor_settings")
        self.assertEqual(
            _attrs(response),
            {"font_family": "dank-mono", "font_size": 13, **DEFAULTS, "customized": False},
        )

    async def test_update_persists_and_show_returns_saved_values(self):
        response = await self.patch(URL, json={"font_family": "jetbrains-mono", "font_size": 16})

        response.assert_ok()
        self.assertEqual(
            _attrs(response),
            {"font_family": "jetbrains-mono", "font_size": 16, **DEFAULTS, "customized": True},
        )
        self.assertEqual(
            _attrs(await self.get(URL)),
            {"font_family": "jetbrains-mono", "font_size": 16, **DEFAULTS, "customized": True},
        )

    async def test_update_overwrites_the_previous_value(self):
        await self.patch(URL, json={"font_family": "monaco", "font_size": 11})
        await self.patch(URL, json={"font_family": "fira-code", "font_size": 20})

        self.assertEqual(await GlobalSettings.where("key", "editor").count(), 1)
        self.assertEqual(_attrs(await self.get(URL))["font_family"], "fira-code")

    async def test_update_rejects_unknown_font_family(self):
        response = await self.patch(URL, json={"font_family": "comic-sans", "font_size": 13})

        response.assert_status(422)
        self.assertIsNone(await GlobalSettings.where("key", "editor").first())

    async def test_update_rejects_sizes_outside_11_to_20(self):
        for size in (10, 21, "14"):
            response = await self.patch(URL, json={"font_family": "fira-code", "font_size": size})
            response.assert_status(422)

    async def test_show_falls_back_to_defaults_for_a_corrupt_row(self):
        await GlobalSettings.create({"key": "editor", "value": json.dumps({"font_size": 99})})

        self.assertEqual(
            _attrs(await self.get(URL)),
            {"font_family": "dank-mono", "font_size": 13, **DEFAULTS, "customized": False},
        )

    async def test_update_persists_file_tree_filters(self):
        filters = {
            "hide_hidden": True,
            "hide_ignored": True,
            "hidden_patterns": ["*.log", "build/"],
        }
        response = await self.patch(URL, json={"font_family": "monaco", "font_size": 13, **filters})

        response.assert_ok()
        self.assertEqual(
            _attrs(await self.get(URL)),
            {"font_family": "monaco", "font_size": 13, **DEFAULTS, **filters, "customized": True},
        )

    async def test_update_trims_patterns_and_rejects_blank_ones(self):
        response = await self.patch(
            URL, json={"font_family": "monaco", "font_size": 13, "hidden_patterns": ["  dist/ "]}
        )
        self.assertEqual(_attrs(response)["hidden_patterns"], ["dist/"])

        response = await self.patch(
            URL, json={"font_family": "monaco", "font_size": 13, "hidden_patterns": ["  "]}
        )
        response.assert_status(422)

    async def test_rows_saved_before_new_fields_existed_still_load(self):
        await GlobalSettings.create(
            {"key": "editor", "value": json.dumps({"font_family": "monaco", "font_size": 12})}
        )

        self.assertEqual(
            _attrs(await self.get(URL)),
            {"font_family": "monaco", "font_size": 12, **DEFAULTS, "customized": True},
        )

    async def test_update_persists_all_editor_and_theme_preferences(self):
        payload = {
            "font_family": "jetbrains-mono",
            "font_size": 14,
            "hide_hidden": True,
            "hide_ignored": False,
            "hidden_patterns": ["dist/"],
            "open_with": "cursor",
            "open_worktree": False,
            "diff_view": "inline",
            "diff_compare": "latest",
            "diff_context": "10",
            "diff_hide_whitespace": True,
            "word_wrap": "on",
            "tab_size": "2",
            "show_line_numbers": False,
            "show_indent_guides": False,
            "show_whitespace": True,
            "show_minimap": True,
            "theme": "dark",
            "syntax_theme": "vs-dark",
            "format_on_save": False,
            "auto_save": "switch",
            "send_to_agent_shortcut": "⌘⇧L",
            "send_to_agent_target": "ask",
            "send_include_path": False,
        }
        response = await self.patch(URL, json=payload)

        response.assert_ok()
        self.assertEqual(_attrs(response), {**payload, "customized": True})
        self.assertEqual(_attrs(await self.get(URL)), {**payload, "customized": True})

    async def test_update_rejects_invalid_option_values(self):
        invalid_cases = [
            {"open_with": "notepad"},
            {"diff_view": "split"},
            {"diff_compare": "head"},
            {"diff_context": "5"},
            {"word_wrap": "always"},
            {"tab_size": "8"},
            {"theme": "sepia"},
            {"syntax_theme": "monokai"},
            {"auto_save": "instant"},
            {"send_to_agent_target": "default"},
            {"send_to_agent_shortcut": "   "},
        ]
        for override in invalid_cases:
            response = await self.patch(
                URL, json={"font_family": "jetbrains-mono", "font_size": 13, **override}
            )
            response.assert_status(422)
