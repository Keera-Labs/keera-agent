from app.domain.settings.exceptions import McpServerValidationError
from app.domain.settings.models import ProjectMcpOverride
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.models.Project import Project


class ProjectMcpServerDeleteAction:
    def __init__(self, project_id: int, server_id: int) -> None:
        self.project_id = project_id
        self.server_id = server_id
        self.servers = McpServerRepository()

    @staticmethod
    def prepare(project_id: int, server_id: int) -> "ProjectMcpServerDeleteAction":
        return ProjectMcpServerDeleteAction(project_id=project_id, server_id=server_id)

    async def handle(self) -> str | None:
        await Project.find_or_fail(self.project_id)
        server = await self.servers.find_or_fail(self.server_id)

        if server.project_id is None:
            await (
                ProjectMcpOverride.where("project_id", self.project_id)
                .where("mcp_server_id", int(server.id))
                .delete()
            )
            return None

        if int(server.project_id) != int(self.project_id):
            raise McpServerValidationError("Server does not belong to this project.")

        removed_name = server.name
        await server.delete()
        return removed_name
