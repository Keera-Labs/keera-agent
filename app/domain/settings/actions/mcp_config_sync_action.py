from app.domain.settings.data.mcp_config_writer import McpConfigWriter, SyncableMcpServer
from app.domain.settings.models import McpServer
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.domain.settings.services.mcp_resolution import (
    as_bool,
    normalize_providers,
    parse_json_dict,
    parse_json_list,
)
from app.models.Project import Project


def _to_syncable(server: McpServer, enabled: bool) -> SyncableMcpServer:
    return SyncableMcpServer(
        name=server.name,
        transport=server.transport or "stdio",
        command=server.command,
        args=parse_json_list(server.args),
        url=server.url,
        env=parse_json_dict(server.env),
        enabled=enabled,
        providers=normalize_providers(server.providers),
    )


class McpConfigSyncAction:
    def __init__(
        self,
        writer: McpConfigWriter,
        project_id: int | None = None,
        removed_names: set[str] | None = None,
    ) -> None:
        self.writer = writer
        self.project_id = project_id
        self.removed_names = set(removed_names or set())
        self.servers = McpServerRepository()

    @staticmethod
    def prepare(
        writer: McpConfigWriter,
        project_id: int | None = None,
        removed_names: set[str] | None = None,
    ) -> "McpConfigSyncAction":
        return McpConfigSyncAction(
            writer=writer,
            project_id=project_id,
            removed_names=removed_names,
        )

    async def handle(self) -> dict[str, int]:
        global_servers = await self.servers.all_global()
        global_names = {s.name for s in global_servers if getattr(s, "name", None)}

        codex_changed = 0
        gemini_changed = 0
        if self.project_id is None:
            global_managed_names = global_names | self.removed_names
            global_syncable = [_to_syncable(s, as_bool(s.enabled)) for s in global_servers]
            codex_changed = int(self.writer.sync_codex(global_syncable, global_managed_names))
            gemini_changed = int(self.writer.sync_gemini(global_syncable, global_managed_names))
            projects = list(await Project.all())
        else:
            project = await Project.find(self.project_id)
            projects = [project] if project is not None else []

        projects_changed = 0
        for project in projects:
            if not getattr(project, "path", None):
                continue
            effective = await self.servers.effective_for_project(int(project.id))
            syncable = [_to_syncable(item.server, item.effective_enabled) for item in effective]
            project_managed_names = (
                global_names
                | {item.server.name for item in effective if getattr(item.server, "name", None)}
                | self.removed_names
            )
            if self.writer.sync_project_claude(project.path, syncable, project_managed_names):
                projects_changed += 1

        return {
            "codex": codex_changed,
            "gemini": gemini_changed,
            "projects": projects_changed,
        }
