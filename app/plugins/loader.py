import hashlib
import importlib
import importlib.util
import logging
import re
from pathlib import Path

from app.domain.plugins.exceptions import PluginValidationError
from app.plugins.base import Plugin
from app.plugins.registry import PluginRegistry

logger = logging.getLogger("keera.plugins")

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

_RAW_FORBIDDEN_PLUGIN_ROOTS = (
    Path("/"),
    Path("/etc"),
    Path("/usr"),
    Path("/bin"),
    Path("/sbin"),
    Path("/System"),
    Path("/Library"),
    Path("/proc"),
    Path("/sys"),
    Path("/dev"),
    Path("/boot"),
    Path("/root"),
)

FORBIDDEN_PLUGIN_ROOTS = frozenset(
    {root for raw in _RAW_FORBIDDEN_PLUGIN_ROOTS for root in (raw, raw.resolve())}
)


def validate_custom_plugin_path(raw_path: str) -> Path:
    stripped = (raw_path or "").strip()
    if not stripped:
        raise PluginValidationError("Plugin path is required.")
    if "\x00" in stripped:
        raise PluginValidationError("Plugin path contains invalid characters.")

    raw = Path(stripped)
    if ".." in raw.parts:
        raise PluginValidationError("Plugin path must not contain '..' traversal segments.")

    expanded = raw.expanduser()
    if not expanded.is_absolute():
        raise PluginValidationError("Plugin path must be an absolute path.")

    resolved = expanded.resolve()
    for forbidden in FORBIDDEN_PLUGIN_ROOTS:
        if resolved == forbidden:
            raise PluginValidationError("Plugin path cannot point to a system directory.")
        if forbidden != Path("/") and resolved.is_relative_to(forbidden):
            raise PluginValidationError("Plugin path cannot reside inside a system directory.")

    if not resolved.exists() or not resolved.is_dir():
        raise PluginValidationError("Plugin path must point to an existing directory.")

    provider_file = resolved / "provider.py"
    if not provider_file.exists() or not provider_file.is_file():
        raise PluginValidationError("Plugin directory must contain a provider.py file.")

    resolved_provider = provider_file.resolve()
    if not resolved_provider.is_relative_to(resolved):
        raise PluginValidationError("provider.py must reside inside the plugin directory.")

    return resolved


def load_custom_plugin(raw_path: str) -> Plugin:
    resolved = validate_custom_plugin_path(raw_path)
    provider_file = resolved / "provider.py"
    path_digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:12]
    module_name = f"keera_custom_plugin_{path_digest}"

    spec = importlib.util.spec_from_file_location(module_name, provider_file)
    if spec is None or spec.loader is None:
        raise PluginValidationError("Unable to load provider.py as a Python module.")

    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        logger.exception("Failed to execute custom plugin provider at '%s'", resolved)
        raise PluginValidationError("Failed to load plugin provider.py.") from exc

    plugin_cls = _find_plugin_class(module)
    if plugin_cls is None:
        raise PluginValidationError("No Plugin subclass found in provider.py.")

    try:
        plugin = plugin_cls()
    except Exception as exc:
        logger.exception(
            "Failed to instantiate custom plugin '%s' at '%s'", plugin_cls.__name__, resolved
        )
        raise PluginValidationError("Failed to instantiate plugin class.") from exc
    if not plugin.slug or not SLUG_PATTERN.match(plugin.slug):
        raise PluginValidationError(
            "Plugin slug must start with a lowercase letter or digit and contain only lowercase letters, digits, '-' or '_'."
        )
    if not plugin.name or not plugin.name.strip():
        raise PluginValidationError("Plugin must define a non-empty name.")

    plugin.path = str(resolved)
    plugin.source = "custom"
    return plugin


def discover(plugins_dir: Path) -> list[Plugin]:
    found: list[Plugin] = []
    if not plugins_dir.is_dir():
        return found

    for entry in sorted(plugins_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith((".", "_")):
            continue
        if not (entry / "provider.py").exists():
            continue

        module_name = f"{plugins_dir.name}.{entry.name}.provider"
        try:
            module = importlib.import_module(module_name)
        except Exception:
            logger.exception("Failed to import plugin provider '%s'", module_name)
            continue

        plugin_cls = _find_plugin_class(module)
        if plugin_cls is None:
            logger.warning("No Plugin subclass found in '%s'", module_name)
            continue

        plugin = plugin_cls()
        if not plugin.slug:
            logger.warning("Plugin in '%s' has no slug; skipping", module_name)
            continue
        plugin.path = str(entry)
        plugin.source = "builtin"
        found.append(plugin)

    return found


def _find_plugin_class(module) -> type[Plugin] | None:
    for obj in vars(module).values():
        if isinstance(obj, type) and issubclass(obj, Plugin) and obj is not Plugin:
            return obj
    return None


async def sync_active(registry: PluginRegistry) -> None:
    from app.models.Plugin import Plugin as PluginModel

    rows = {row.slug: row for row in await PluginModel.all()}

    for plugin in list(registry.all()):
        row = rows.get(plugin.slug)
        if row is None:
            await PluginModel.create(
                {
                    "slug": plugin.slug,
                    "name": plugin.name,
                    "description": plugin.description,
                    "path": plugin.path,
                    "source": plugin.source,
                    "active": False,
                }
            )
            continue

        await row.update(
            {
                "name": plugin.name,
                "description": plugin.description,
                "path": plugin.path,
                "source": plugin.source,
            }
        )
        if row.active:
            registry.activate(plugin.slug)

    for slug, row in rows.items():
        if row.source != "custom" or registry.get(slug) is not None or not row.path:
            continue
        try:
            plugin = load_custom_plugin(row.path)
        except PluginValidationError:
            logger.warning("Skipping custom plugin '%s' at invalid path '%s'", slug, row.path)
            continue
        if plugin.slug != slug:
            logger.warning(
                "Skipping custom plugin '%s' at '%s': slug mismatch '%s'",
                slug,
                row.path,
                plugin.slug,
            )
            continue
        if registry.get(plugin.slug) is not None:
            logger.warning(
                "Skipping custom plugin '%s' at '%s': slug already registered",
                slug,
                row.path,
            )
            continue
        registry.register(plugin)
        if row.active:
            try:
                registry.activate(plugin.slug)
            except Exception:
                logger.exception("Failed to activate custom plugin '%s' at boot", plugin.slug)
