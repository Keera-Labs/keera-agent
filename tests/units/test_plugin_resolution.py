import tempfile
from pathlib import Path

from app.domain.plugins.exceptions import PluginValidationError
from app.domain.plugins.services.plugin_resolution import effective_enabled, has_project_override
from app.plugins.loader import load_custom_plugin, validate_custom_plugin_path
from tests.test_case import TestCase


class TestPluginResolution(TestCase):
    def test_effective_enabled_matrix(self):
        self.assertTrue(effective_enabled(True, None))
        self.assertFalse(effective_enabled(False, None))
        self.assertFalse(effective_enabled(True, False))
        self.assertTrue(effective_enabled(False, True))

    def test_has_project_override(self):
        self.assertFalse(has_project_override(None, None))
        self.assertFalse(has_project_override(None, {}))
        self.assertFalse(has_project_override(None, {"project_key": "", "sync_tasks": False}))
        self.assertTrue(has_project_override(True, {}))
        self.assertTrue(has_project_override(False, {}))
        self.assertTrue(has_project_override(None, {"project_key": "SAL"}))
        self.assertTrue(has_project_override(None, {"sync_tasks": True}))

    def test_validate_custom_plugin_path_rejects_unsafe_paths(self):
        with self.assertRaises(PluginValidationError):
            validate_custom_plugin_path("")

        with self.assertRaises(PluginValidationError):
            validate_custom_plugin_path("/tmp/foo\x00bar")

        with self.assertRaises(PluginValidationError):
            validate_custom_plugin_path("/tmp/foo/../bar")

        with self.assertRaises(PluginValidationError):
            validate_custom_plugin_path("relative/plugin")

        for system_path in ("/", "/etc", "/etc/subdir", "/usr", "/bin"):
            with self.assertRaises(PluginValidationError) as ctx:
                validate_custom_plugin_path(system_path)
            self.assertIn("system directory", str(ctx.exception))

    def test_validate_custom_plugin_path_rejects_symlink_to_system_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            link_to_etc = Path(tmp) / "etc_link"
            link_to_etc.symlink_to(Path("/etc"))

            with self.assertRaises(PluginValidationError) as ctx:
                validate_custom_plugin_path(str(link_to_etc))
            self.assertIn("system directory", str(ctx.exception))

            link_to_bin = Path(tmp) / "usr_bin_link"
            link_to_bin.symlink_to(Path("/usr/bin"))

            with self.assertRaises(PluginValidationError) as ctx:
                validate_custom_plugin_path(str(link_to_bin))
            self.assertIn("system directory", str(ctx.exception))

    def test_load_custom_plugin_wraps_instantiation_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp) / "broken_init"
            plugin_dir.mkdir()
            (plugin_dir / "provider.py").write_text(
                "from app.plugins.base import Plugin\n"
                "class BrokenInitPlugin(Plugin):\n"
                "    slug = 'broken-init'\n"
                "    name = 'Broken Init'\n"
                "    def __init__(self):\n"
                "        raise RuntimeError('init exploded')\n",
                encoding="utf-8",
            )

            with self.assertRaises(PluginValidationError) as ctx:
                load_custom_plugin(str(plugin_dir))
            self.assertEqual(str(ctx.exception), "Failed to instantiate plugin class.")
            self.assertIsInstance(ctx.exception.__cause__, RuntimeError)

    def test_validate_custom_plugin_path_requires_provider_file_inside_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp) / "my_plugin"
            plugin_dir.mkdir()

            with self.assertRaises(PluginValidationError):
                validate_custom_plugin_path(str(plugin_dir))

            outside_file = Path(tmp) / "outside.py"
            outside_file.write_text("class X: pass\n", encoding="utf-8")
            (plugin_dir / "provider.py").symlink_to(outside_file)

            with self.assertRaises(PluginValidationError):
                validate_custom_plugin_path(str(plugin_dir))

            (plugin_dir / "provider.py").unlink()
            (plugin_dir / "provider.py").write_text("class X: pass\n", encoding="utf-8")

            resolved = validate_custom_plugin_path(str(plugin_dir))
            self.assertEqual(resolved, plugin_dir.resolve())
