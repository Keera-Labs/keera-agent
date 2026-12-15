import json
import re
from dataclasses import dataclass

from app.domain.settings.constants.mcp import MCP_PROVIDERS, REDACTED_ENV_VALUE
from app.domain.settings.exceptions import McpServerValidationError
from app.domain.settings.models import McpServer, ProjectMcpOverride

_ENV_VAR_REF_PATTERN = re.compile(r"^\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})$")


def parse_json_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


def parse_json_dict(value) -> dict[str, str]:
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except (ValueError, TypeError):
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(k): str(v) for k, v in parsed.items()}


def normalize_providers(value) -> list[str]:
    items = parse_json_list(value)
    seen: list[str] = []
    for item in items:
        if item in MCP_PROVIDERS and item not in seen:
            seen.append(item)
    return seen


def as_bool(value, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return (
        bool(int(value)) if isinstance(value, (int, str)) and str(value).isdigit() else bool(value)
    )


def is_env_var_reference(value: str) -> bool:
    return bool(_ENV_VAR_REF_PATTERN.match(value))


def redact_env_values(env: dict[str, str]) -> dict[str, str]:
    redacted: dict[str, str] = {}
    for key, val in env.items():
        if val == "" or is_env_var_reference(val):
            redacted[key] = val
        else:
            redacted[key] = REDACTED_ENV_VALUE
    return redacted


def merge_redacted_env(
    incoming: dict[str, str],
    existing: dict[str, str],
) -> dict[str, str]:
    merged: dict[str, str] = {}
    for key, val in incoming.items():
        if val == REDACTED_ENV_VALUE:
            if key not in existing:
                raise McpServerValidationError(
                    f"Environment variable '{key}' cannot use the redacted placeholder without an existing value."
                )
            merged[key] = existing[key]
        else:
            merged[key] = val
    return merged


@dataclass(frozen=True)
class EffectiveMcpServer:
    server: McpServer
    scope: str
    effective_enabled: bool
    has_override: bool
    override_enabled: bool | None


def resolve_project_mcp_servers(
    global_servers: list[McpServer],
    project_servers: list[McpServer],
    overrides: list[ProjectMcpOverride],
) -> list[EffectiveMcpServer]:
    override_by_server_id = {int(o.mcp_server_id): o for o in overrides}
    resolved: list[EffectiveMcpServer] = []

    for server in global_servers:
        override = override_by_server_id.get(int(server.id))
        override_enabled = as_bool(override.enabled) if override is not None else None
        effective_enabled = (
            override_enabled if override_enabled is not None else as_bool(server.enabled)
        )
        resolved.append(
            EffectiveMcpServer(
                server=server,
                scope="global",
                effective_enabled=effective_enabled,
                has_override=override is not None,
                override_enabled=override_enabled,
            )
        )

    for server in project_servers:
        resolved.append(
            EffectiveMcpServer(
                server=server,
                scope="project",
                effective_enabled=as_bool(server.enabled),
                has_override=False,
                override_enabled=None,
            )
        )

    return resolved
