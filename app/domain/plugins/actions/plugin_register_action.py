from app.domain.plugins.exceptions import PluginConflictError
from app.models.Plugin import Plugin as PluginModel
from app.plugins.base import Plugin
from app.plugins.loader import load_custom_plugin
from app.plugins.registry import PluginRegistry


class PluginRegisterAction:
    def __init__(self, registry: PluginRegistry, path: str) -> None:
        self.registry = registry
        self.path = path

    @staticmethod
    def prepare(registry: PluginRegistry, path: str) -> "PluginRegisterAction":
        return PluginRegisterAction(registry=registry, path=path)

    async def handle(self) -> Plugin:
        plugin = load_custom_plugin(self.path)
        if self.registry.get(plugin.slug) is not None:
            raise PluginConflictError(f"Plugin '{plugin.slug}' is already registered.")

        existing = await PluginModel.where("slug", plugin.slug).first()
        if existing is not None:
            raise PluginConflictError(f"Plugin '{plugin.slug}' is already registered.")

        await PluginModel.create(
            {
                "slug": plugin.slug,
                "name": plugin.name,
                "description": plugin.description,
                "path": plugin.path,
                "source": "custom",
                "config": {},
                "active": False,
            }
        )
        self.registry.register(plugin)
        return plugin
