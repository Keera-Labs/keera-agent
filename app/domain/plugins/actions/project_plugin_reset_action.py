from app.domain.plugins.exceptions import PluginNotFoundError
from app.domain.plugins.repositories.project_plugin_repository import ProjectPluginRepository
from app.models.Project import Project
from app.plugins.registry import PluginRegistry


class ProjectPluginResetAction:
    def __init__(self, registry: PluginRegistry, project_id: int, plugin_slug: str) -> None:
        self.registry = registry
        self.project_id = project_id
        self.plugin_slug = plugin_slug
        self.project_plugins = ProjectPluginRepository()

    @staticmethod
    def prepare(
        registry: PluginRegistry, project_id: int, plugin_slug: str
    ) -> "ProjectPluginResetAction":
        return ProjectPluginResetAction(
            registry=registry, project_id=project_id, plugin_slug=plugin_slug
        )

    async def handle(self) -> None:
        await Project.find_or_fail(self.project_id)
        if self.registry.get(self.plugin_slug) is None:
            raise PluginNotFoundError(f"Plugin '{self.plugin_slug}' not found.")

        existing = await self.project_plugins.find_for_project(self.project_id, self.plugin_slug)
        if existing is not None:
            await existing.delete()
