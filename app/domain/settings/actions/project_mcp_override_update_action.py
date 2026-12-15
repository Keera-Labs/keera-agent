from app.domain.settings.actions.mcp_server_update_action import McpServerUpdateAction
from app.domain.settings.exceptions import McpServerValidationError
from app.domain.settings.models import ProjectMcpOverride
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.domain.settings.services.mcp_resolution import EffectiveMcpServer, as_bool
from app.models.Project import Project


class ProjectMcpOverrideUpdateAction:
    def __init__(self, project_id: int, server_id: int, payload: dict) -> None:
        self.project_id = project_id
        self.server_id = server_id
        self.payload = payload
        self.servers = McpServerRepository()

    @staticmethod
    def prepare(project_id: int, server_id: int, payload: dict) -> "ProjectMcpOverrideUpdateAction":
        return ProjectMcpOverrideUpdateAction(
            project_id=project_id,
            server_id=server_id,
            payload=payload,
        )

    async def handle(self) -> tuple[EffectiveMcpServer, str | None]:
        await Project.find_or_fail(self.project_id)
        server = await self.servers.find_or_fail(self.server_id)

        if server.project_id is not None:
            if int(server.project_id) != int(self.project_id):
                raise McpServerValidationError("Server does not belong to this project.")
            updated, renamed_from = await McpServerUpdateAction.prepare(
                int(server.id), self.payload
            ).apply_update(server, self.payload)
            return (
                EffectiveMcpServer(
                    server=updated,
                    scope="project",
                    effective_enabled=as_bool(updated.enabled),
                    has_override=False,
                    override_enabled=None,
                ),
                renamed_from,
            )

        if "enabled" not in self.payload or self.payload["enabled"] is None:
            raise McpServerValidationError("Enabled flag is required for project override.")

        enabled = bool(self.payload["enabled"])
        override = await self.servers.find_override(self.project_id, int(server.id))
        if override is None:
            await ProjectMcpOverride.create(
                {
                    "project_id": self.project_id,
                    "mcp_server_id": int(server.id),
                    "enabled": enabled,
                }
            )
        else:
            await override.update({"enabled": enabled})

        return (
            EffectiveMcpServer(
                server=server,
                scope="global",
                effective_enabled=enabled,
                has_override=True,
                override_enabled=enabled,
            ),
            None,
        )
