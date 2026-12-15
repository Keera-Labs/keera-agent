from app.domain.settings.actions.mcp_server_store_action import validate_mcp_server_fields
from app.domain.settings.exceptions import McpServerConflictError
from app.domain.settings.models import McpServer
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.domain.settings.services.mcp_resolution import (
    normalize_providers,
    parse_json_dict,
    parse_json_list,
)


class McpServerUpdateAction:
    def __init__(self, server_id: int, payload: dict) -> None:
        self.server_id = server_id
        self.payload = payload
        self.servers = McpServerRepository()

    @staticmethod
    def prepare(server_id: int, payload: dict) -> "McpServerUpdateAction":
        return McpServerUpdateAction(server_id=server_id, payload=payload)

    async def handle(self) -> tuple[McpServer, str | None]:
        server = await self.servers.find_global_or_fail(self.server_id)
        return await self.apply_update(server, self.payload)

    async def apply_update(self, server: McpServer, payload: dict) -> tuple[McpServer, str | None]:
        previous_name = server.name
        name = str(payload["name"]).strip() if "name" in payload else server.name
        transport = str(payload["transport"]) if "transport" in payload else server.transport
        command = (
            payload["command"].strip()
            if "command" in payload
            and isinstance(payload["command"], str)
            and payload["command"].strip()
            else (None if "command" in payload else server.command)
        )
        url = (
            payload["url"].strip()
            if "url" in payload and isinstance(payload["url"], str) and payload["url"].strip()
            else (None if "url" in payload else server.url)
        )
        source = str(payload["source"]) if "source" in payload else server.source

        validate_mcp_server_fields(name, transport, command, url, source)

        if name != previous_name:
            existing = await self.servers.find_by_name_in_scope(name, server.project_id)
            if existing is not None and int(existing.id) != int(server.id):
                raise McpServerConflictError(f"An MCP server named '{name}' already exists.")

        updates: dict = {
            "name": name,
            "transport": transport,
            "command": command if transport == "stdio" else None,
            "url": url if transport == "http" else None,
            "source": source,
        }
        if "args" in payload:
            updates["args"] = parse_json_list(payload["args"]) if transport == "stdio" else []
        elif transport == "http":
            updates["args"] = []
        if "env" in payload:
            updates["env"] = parse_json_dict(payload["env"])
        if "enabled" in payload:
            updates["enabled"] = bool(payload["enabled"])
        if "providers" in payload:
            updates["providers"] = normalize_providers(payload["providers"])

        await server.update(updates)
        renamed_from = previous_name if name != previous_name else None
        return server, renamed_from
