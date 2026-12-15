from app.domain.settings.constants.mcp import (
    MCP_PROVIDERS,
    MCP_SOURCES,
    MCP_TRANSPORTS,
    RESERVED_MCP_NAMES,
)
from app.domain.settings.exceptions import McpServerConflictError, McpServerValidationError
from app.domain.settings.models import McpServer
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.domain.settings.services.mcp_resolution import (
    normalize_providers,
    parse_json_dict,
    parse_json_list,
)
from app.models.Project import Project


def validate_mcp_server_fields(
    name: str,
    transport: str,
    command: str | None,
    url: str | None,
    source: str,
) -> None:
    cleaned_name = name.strip()
    if not cleaned_name:
        raise McpServerValidationError("Server name is required.")
    if cleaned_name in RESERVED_MCP_NAMES:
        raise McpServerValidationError(f"Server name '{cleaned_name}' is reserved by keera.")
    if transport not in MCP_TRANSPORTS:
        raise McpServerValidationError("Transport must be 'stdio' or 'http'.")
    if source not in MCP_SOURCES:
        raise McpServerValidationError("Source must be 'user' or 'plugin'.")
    if transport == "stdio" and not (command and command.strip()):
        raise McpServerValidationError("Command is required for stdio transport.")
    if transport == "http" and not (url and url.strip()):
        raise McpServerValidationError("URL is required for http transport.")


class McpServerStoreAction:
    def __init__(self, payload: dict, project_id: int | None = None) -> None:
        self.payload = payload
        self.project_id = project_id
        self.servers = McpServerRepository()

    @staticmethod
    def prepare(payload: dict, project_id: int | None = None) -> "McpServerStoreAction":
        return McpServerStoreAction(payload=payload, project_id=project_id)

    async def handle(self) -> McpServer:
        if self.project_id is not None:
            await Project.find_or_fail(self.project_id)

        name = str(self.payload.get("name") or "").strip()
        transport = str(self.payload.get("transport") or "stdio")
        command = self.payload.get("command")
        command = command.strip() if isinstance(command, str) and command.strip() else None
        url = self.payload.get("url")
        url = url.strip() if isinstance(url, str) and url.strip() else None
        source = str(self.payload.get("source") or "user")

        validate_mcp_server_fields(name, transport, command, url, source)

        existing = await self.servers.find_by_name_in_scope(name, self.project_id)
        if existing is not None:
            raise McpServerConflictError(f"An MCP server named '{name}' already exists.")

        raw_providers = self.payload.get("providers")
        providers = (
            list(MCP_PROVIDERS) if raw_providers is None else normalize_providers(raw_providers)
        )

        return await McpServer.create(
            {
                "project_id": self.project_id,
                "name": name,
                "transport": transport,
                "command": command if transport == "stdio" else None,
                "args": parse_json_list(self.payload.get("args")) if transport == "stdio" else [],
                "url": url if transport == "http" else None,
                "env": parse_json_dict(self.payload.get("env")),
                "enabled": bool(self.payload.get("enabled", True)),
                "providers": providers,
                "source": source,
            }
        )
