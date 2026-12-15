import re
from urllib.parse import urlparse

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

_ENV_KEY_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def _has_whitespace_or_control_chars(value: str) -> bool:
    return any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value)


def validate_mcp_server_fields(
    name: str,
    transport: str,
    command: str | None,
    url: str | None,
    source: str,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
) -> None:
    if _has_control_chars(name):
        raise McpServerValidationError("Server name cannot contain control characters.")
    cleaned_name = name.strip()
    if not cleaned_name:
        raise McpServerValidationError("Server name is required.")
    if cleaned_name.lower() in RESERVED_MCP_NAMES:
        raise McpServerValidationError(f"Server name '{cleaned_name}' is reserved by keera.")
    if transport not in MCP_TRANSPORTS:
        raise McpServerValidationError("Transport must be 'stdio' or 'http'.")
    if source not in MCP_SOURCES:
        raise McpServerValidationError("Source must be 'user' or 'plugin'.")
    if transport == "stdio":
        if command is None or not command.strip():
            raise McpServerValidationError("Command is required for stdio transport.")
        if _has_whitespace_or_control_chars(command):
            raise McpServerValidationError(
                "Command cannot contain whitespace or control characters."
            )
        for arg in args or []:
            if _has_control_chars(arg):
                raise McpServerValidationError("Arguments cannot contain control characters.")
    if transport == "http":
        if url is None or not url.strip():
            raise McpServerValidationError("URL is required for http transport.")
        if _has_whitespace_or_control_chars(url):
            raise McpServerValidationError("URL cannot contain whitespace or control characters.")
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
            raise McpServerValidationError("URL must be a valid http or https URL.")
    for key, val in (env or {}).items():
        if not _ENV_KEY_PATTERN.match(key):
            raise McpServerValidationError(f"Invalid environment variable name '{key}'.")
        if "\x00" in val:
            raise McpServerValidationError(
                f"Environment variable '{key}' cannot contain null bytes."
            )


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

        raw_name = str(self.payload.get("name") or "")
        name = raw_name.strip()
        transport = str(self.payload.get("transport") or "stdio")
        raw_command = self.payload.get("command")
        command = raw_command if isinstance(raw_command, str) else None
        raw_url = self.payload.get("url")
        url = raw_url if isinstance(raw_url, str) else None
        source = str(self.payload.get("source") or "user")
        args = parse_json_list(self.payload.get("args")) if transport == "stdio" else []
        env = parse_json_dict(self.payload.get("env"))

        validate_mcp_server_fields(raw_name, transport, command, url, source, args=args, env=env)

        if await self.servers.has_name_collision(name, self.project_id):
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
                "args": args,
                "url": url if transport == "http" else None,
                "env": env,
                "enabled": bool(self.payload.get("enabled", True)),
                "providers": providers,
                "source": source,
            }
        )
