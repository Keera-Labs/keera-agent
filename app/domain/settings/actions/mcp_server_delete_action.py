from app.domain.settings.models import ProjectMcpOverride
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository


class McpServerDeleteAction:
    def __init__(self, server_id: int) -> None:
        self.server_id = server_id
        self.servers = McpServerRepository()

    @staticmethod
    def prepare(server_id: int) -> "McpServerDeleteAction":
        return McpServerDeleteAction(server_id=server_id)

    async def handle(self) -> str:
        server = await self.servers.find_global_or_fail(self.server_id)
        removed_name = server.name
        await ProjectMcpOverride.where("mcp_server_id", server.id).delete()
        await server.delete()
        return removed_name
