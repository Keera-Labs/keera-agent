from typing import Any

from app.domain.plugins.exceptions import PluginNotFoundError
from app.domain.plugins.models.project_plugin import ProjectPlugin
from app.domain.plugins.repositories.project_plugin_repository import ProjectPluginRepository
from app.domain.plugins.services.plugin_resolution import has_project_override
from app.models.Project import Project
from app.plugins.registry import PluginRegistry


class ProjectPluginUpdateAction:
    def __init__(
        self,
        registry: PluginRegistry,
        project_id: int,
        plugin_slug: str,
        enabled: bool | None = None,
        update_enabled: bool = False,
        config: dict[str, Any] | None = None,
        update_config: bool = False,
    ) -> None:
        self.registry = registry
        self.project_id = project_id
        self.plugin_slug = plugin_slug
        self.enabled = enabled
        self.update_enabled = update_enabled
        self.config = config
        self.update_config = update_config
        self.project_plugins = ProjectPluginRepository()

    @staticmethod
    def prepare(
        registry: PluginRegistry,
        project_id: int,
        plugin_slug: str,
        enabled: bool | None = None,
        update_enabled: bool = False,
        config: dict[str, Any] | None = None,
        update_config: bool = False,
    ) -> "ProjectPluginUpdateAction":
        return ProjectPluginUpdateAction(
            registry=registry,
            project_id=project_id,
            plugin_slug=plugin_slug,
            enabled=enabled,
            update_enabled=update_enabled,
            config=config,
            update_config=update_config,
        )

    async def handle(self) -> ProjectPlugin | None:
        await Project.find_or_fail(self.project_id)
        if self.registry.get(self.plugin_slug) is None:
            raise PluginNotFoundError(f"Plugin '{self.plugin_slug}' not found.")

        existing = await self.project_plugins.find_for_project(self.project_id, self.plugin_slug)
        next_enabled = existing.enabled if existing is not None else None
        next_config = dict(existing.config or {}) if existing is not None else {}

        if self.update_enabled:
            next_enabled = self.enabled
        if self.update_config:
            next_config = dict(self.config) if isinstance(self.config, dict) else {}

        if not has_project_override(next_enabled, next_config):
            if existing is not None:
                await existing.delete()
            return None

        if existing is None:
            return await ProjectPlugin.create(
                {
                    "project_id": self.project_id,
                    "plugin_slug": self.plugin_slug,
                    "enabled": next_enabled,
                    "config": next_config,
                }
            )

        await existing.update({"enabled": next_enabled, "config": next_config})
        return await self.project_plugins.find_for_project(self.project_id, self.plugin_slug)
