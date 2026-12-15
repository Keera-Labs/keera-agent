from app.domain.plugins.models.project_plugin import ProjectPlugin
from app.domain.plugins.services.plugin_resolution import has_project_override


class ProjectPluginRepository:
    async def for_project(self, project_id: int) -> list[ProjectPlugin]:
        return list(await ProjectPlugin.where("project_id", project_id).get())

    async def find_for_project(self, project_id: int, plugin_slug: str) -> ProjectPlugin | None:
        return (
            await ProjectPlugin.where("project_id", project_id)
            .where("plugin_slug", plugin_slug)
            .first()
        )

    async def overrides_for_project(self, project_id: int) -> dict[str, bool]:
        rows = await self.for_project(project_id)
        return {row.plugin_slug: bool(row.enabled) for row in rows if row.enabled is not None}

    async def override_counts_by_project(self) -> dict[int, int]:
        rows = await ProjectPlugin.all()
        counts: dict[int, int] = {}
        for row in rows:
            if has_project_override(row.enabled, row.config):
                key = int(row.project_id)
                counts[key] = counts.get(key, 0) + 1
        return counts
