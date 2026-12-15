from app.domain.settings.models import McpServer, ProjectMcpOverride
from app.domain.settings.services.mcp_resolution import (
    EffectiveMcpServer,
    resolve_project_mcp_servers,
)


class McpServerRepository:
    async def find_or_fail(self, server_id: int) -> McpServer:
        return await McpServer.find_or_fail(server_id)

    async def find_global_or_fail(self, server_id: int) -> McpServer:
        return await McpServer.where_null("project_id").find_or_fail(server_id)

    async def all_global(self) -> list[McpServer]:
        return list(await McpServer.where_null("project_id").order_by("id", "asc").get())

    async def for_project_only(self, project_id: int) -> list[McpServer]:
        return list(await McpServer.where("project_id", project_id).order_by("id", "asc").get())

    async def overrides_for_project(self, project_id: int) -> list[ProjectMcpOverride]:
        return list(
            await ProjectMcpOverride.where("project_id", project_id).order_by("id", "asc").get()
        )

    async def find_override(self, project_id: int, server_id: int) -> ProjectMcpOverride | None:
        return (
            await ProjectMcpOverride.where("project_id", project_id)
            .where("mcp_server_id", server_id)
            .first()
        )

    async def find_by_name_in_scope(self, name: str, project_id: int | None) -> McpServer | None:
        query = McpServer.where("name", name)
        if project_id is None:
            query = query.where_null("project_id")
        else:
            query = query.where("project_id", project_id)
        return await query.first()

    async def has_name_collision(
        self,
        name: str,
        project_id: int | None,
        exclude_id: int | None = None,
    ) -> bool:
        if project_id is None:
            matches = list(await McpServer.where("name", name).get())
            return any(exclude_id is None or int(row.id) != exclude_id for row in matches)

        same_project = await self.find_by_name_in_scope(name, project_id)
        if same_project is not None and (exclude_id is None or int(same_project.id) != exclude_id):
            return True

        global_match = await self.find_by_name_in_scope(name, None)
        return global_match is not None and (
            exclude_id is None or int(global_match.id) != exclude_id
        )

    async def effective_for_project(self, project_id: int) -> list[EffectiveMcpServer]:
        global_servers = await self.all_global()
        project_servers = await self.for_project_only(project_id)
        overrides = await self.overrides_for_project(project_id)
        return resolve_project_mcp_servers(global_servers, project_servers, overrides)

    async def all_server_names(self) -> set[str]:
        rows = await McpServer.all()
        return {row.name for row in rows if getattr(row, "name", None)}
