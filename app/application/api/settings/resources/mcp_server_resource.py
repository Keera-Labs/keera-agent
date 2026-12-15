from fastapi_startkit.jsonapi import JsonResource

from app.domain.settings.models import McpServer
from app.domain.settings.services.mcp_resolution import (
    EffectiveMcpServer,
    as_bool,
    normalize_providers,
    parse_json_dict,
    parse_json_list,
    redact_env_values,
)


def _serialize_timestamp(value) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def serialize_mcp_server_attributes(server: McpServer) -> dict:
    data = server.serialize()
    return {
        "project_id": int(data["project_id"]) if data.get("project_id") is not None else None,
        "name": data.get("name", ""),
        "transport": data.get("transport") or "stdio",
        "command": data.get("command"),
        "args": parse_json_list(data.get("args")),
        "url": data.get("url"),
        "env": redact_env_values(parse_json_dict(data.get("env"))),
        "enabled": as_bool(data.get("enabled"), default=True),
        "providers": normalize_providers(data.get("providers")),
        "source": data.get("source") or "user",
        "created_at": _serialize_timestamp(data.get("created_at")),
        "updated_at": _serialize_timestamp(data.get("updated_at")),
    }


def serialize_effective_mcp_server(item: EffectiveMcpServer) -> dict:
    attributes = serialize_mcp_server_attributes(item.server)
    attributes["scope"] = item.scope
    attributes["effective_enabled"] = item.effective_enabled
    attributes["has_override"] = item.has_override
    attributes["override_enabled"] = item.override_enabled
    return {
        "id": int(item.server.id),
        "type": "mcp_server",
        "attributes": attributes,
    }


class McpServerResource(JsonResource[McpServer]):
    def to_attributes(self) -> dict:
        return serialize_mcp_server_attributes(self.model)
