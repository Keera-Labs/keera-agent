from app.domain.settings.actions.mcp_server_store_action import validate_mcp_server_fields
from app.domain.settings.exceptions import McpServerConflictError, McpServerValidationError
from app.domain.settings.models import McpServer
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.domain.settings.services.mcp_resolution import (
    merge_redacted_env,
    normalize_providers,
    parse_json_dict,
    parse_json_list,
)

_NON_NULLABLE_UPDATE_FIELDS = ("name", "transport", "source", "enabled", "providers", "args", "env")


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
        for field in _NON_NULLABLE_UPDATE_FIELDS:
            if field in payload and payload[field] is None:
                raise McpServerValidationError(f"Field '{field}' cannot be null.")

        previous_name = server.name
        raw_name = str(payload["name"]) if "name" in payload else server.name
        name = raw_name.strip()
        transport = str(payload["transport"]) if "transport" in payload else server.transport
        command = (
            payload["command"]
            if "command" in payload and isinstance(payload["command"], str)
            else (None if "command" in payload else server.command)
        )
        url = (
            payload["url"]
            if "url" in payload and isinstance(payload["url"], str)
            else (None if "url" in payload else server.url)
        )
        source = str(payload["source"]) if "source" in payload else server.source
        args = (
            parse_json_list(payload["args"]) if "args" in payload else parse_json_list(server.args)
        )
        if transport == "http":
            args = []

        existing_env = parse_json_dict(server.env)
        if "env" in payload:
            env = merge_redacted_env(parse_json_dict(payload["env"]), existing_env)
        else:
            env = existing_env

        validate_mcp_server_fields(raw_name, transport, command, url, source, args=args, env=env)

        if name != previous_name:
            if await self.servers.has_name_collision(
                name, server.project_id, exclude_id=int(server.id)
            ):
                raise McpServerConflictError(f"An MCP server named '{name}' already exists.")

        updates: dict = {
            "name": name,
            "transport": transport,
            "command": command if transport == "stdio" else None,
            "url": url if transport == "http" else None,
            "source": source,
        }
        if "args" in payload or transport == "http":
            updates["args"] = args
        if "env" in payload:
            updates["env"] = env
        if "enabled" in payload:
            updates["enabled"] = bool(payload["enabled"])
        if "providers" in payload:
            updates["providers"] = normalize_providers(payload["providers"])

        await server.update(updates)
        renamed_from = previous_name if name != previous_name else None
        return server, renamed_from
