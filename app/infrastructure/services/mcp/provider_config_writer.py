import copy
import datetime
import json
import logging
import os
import re
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from app.domain.settings.constants.mcp import RESERVED_MCP_NAMES
from app.domain.settings.data.mcp_config_writer import SyncableMcpServer
from app.utils.json_utils import atomic_write_json

logger = logging.getLogger(__name__)
_BARE_TOML_KEY = re.compile(r"^[A-Za-z0-9_-]+$")


def _is_testing_env() -> bool:
    return os.environ.get("APP_ENV") == "testing" or "pytest" in sys.modules


def default_codex_config_path() -> Path | None:
    codex_home = os.environ.get("CODEX_HOME")
    if _is_testing_env() and not codex_home:
        return None
    base = Path(codex_home or "~/.codex").expanduser()
    return base / "config.toml"


def default_gemini_settings_path() -> Path | None:
    gemini_home = os.environ.get("GEMINI_CLI_HOME")
    if _is_testing_env() and not gemini_home:
        return None
    base = Path(gemini_home).expanduser() if gemini_home else Path.home()
    return base / ".gemini" / "settings.json"


def _load_json_dict(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        logger.warning("Skipping MCP config sync; failed to read JSON file: %s", path)
        return None
    if not isinstance(parsed, dict):
        logger.warning("Skipping MCP config sync; JSON root is not an object: %s", path)
        return None
    return parsed


def _load_toml_dict(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return {}
    try:
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError):
        logger.warning("Skipping MCP config sync; failed to read TOML file: %s", path)
        return None
    if not isinstance(parsed, dict):
        logger.warning("Skipping MCP config sync; TOML root is not a table: %s", path)
        return None
    return parsed


def _claude_entry(server: SyncableMcpServer) -> dict[str, Any]:
    if server.transport == "http":
        return {"type": "http", "url": server.url or ""}
    entry: dict[str, Any] = {"command": server.command or "", "args": list(server.args)}
    if server.env:
        entry["env"] = dict(server.env)
    return entry


def _gemini_entry(server: SyncableMcpServer) -> dict[str, Any]:
    if server.transport == "http":
        return {"httpUrl": server.url or ""}
    entry: dict[str, Any] = {"command": server.command or "", "args": list(server.args)}
    if server.env:
        entry["env"] = dict(server.env)
    return entry


def _codex_entry(server: SyncableMcpServer) -> dict[str, Any]:
    if server.transport == "http":
        return {"url": server.url or ""}
    entry: dict[str, Any] = {"command": server.command or "", "args": list(server.args)}
    if server.env:
        entry["env"] = dict(server.env)
    return entry


def _format_toml_key(key: str) -> str:
    if _BARE_TOML_KEY.match(key):
        return key
    return json.dumps(key)


def _format_toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(_format_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        items = ", ".join(
            f"{_format_toml_key(str(k))} = {_format_toml_value(v)}" for k, v in value.items()
        )
        return "{ " + items + " }" if items else "{}"
    return json.dumps(str(value))


def _serialize_toml_table(data: dict[str, Any], prefix: list[str] | None = None) -> list[str]:
    lines: list[str] = []
    scalars: list[tuple[str, Any]] = []
    tables: list[tuple[str, dict[str, Any]]] = []

    for key, val in data.items():
        if isinstance(val, dict):
            tables.append((str(key), val))
        elif val is not None:
            scalars.append((str(key), val))

    if prefix and (scalars or not tables):
        header = ".".join(_format_toml_key(part) for part in prefix)
        lines.append(f"[{header}]")

    for key, val in scalars:
        lines.append(f"{_format_toml_key(key)} = {_format_toml_value(val)}")

    for key, table in tables:
        if lines and lines[-1] != "":
            lines.append("")
        next_prefix = [*(prefix or []), key]
        lines.extend(_serialize_toml_table(table, next_prefix))

    return lines


def dump_toml(data: dict[str, Any]) -> str:
    lines = _serialize_toml_table(data)
    if not lines:
        return ""
    return "\n".join(lines).rstrip("\n") + "\n"


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def sync_claude_mcp_json(
    directory: str | Path,
    servers: list[SyncableMcpServer],
    managed_names: set[str],
) -> bool:
    expanded = Path(os.path.expanduser(str(directory)))
    if not expanded.is_dir():
        return False

    mcp_path = expanded / ".mcp.json"
    original = _load_json_dict(mcp_path)
    if original is None:
        return False
    updated = copy.deepcopy(original)
    existing_servers = updated.get("mcpServers")
    if not isinstance(existing_servers, dict):
        existing_servers = {}
        updated["mcpServers"] = existing_servers

    active_by_name = {
        server.name: server
        for server in servers
        if server.enabled
        and "claude" in server.providers
        and server.name.lower() not in RESERVED_MCP_NAMES
    }

    for name in managed_names | set(active_by_name.keys()):
        if name.lower() in RESERVED_MCP_NAMES:
            continue
        if name in active_by_name:
            existing_servers[name] = _claude_entry(active_by_name[name])
        else:
            existing_servers.pop(name, None)

    if updated == original and mcp_path.exists():
        return False
    if not existing_servers and not mcp_path.exists():
        return False

    atomic_write_json(str(mcp_path), updated)
    return True


def sync_gemini_settings_json(
    settings_path: Path | None,
    servers: list[SyncableMcpServer],
    managed_names: set[str],
) -> bool:
    if settings_path is None:
        return False

    original = _load_json_dict(settings_path)
    if original is None:
        return False
    updated = copy.deepcopy(original)
    existing_servers = updated.get("mcpServers")
    if not isinstance(existing_servers, dict):
        existing_servers = {}
        updated["mcpServers"] = existing_servers

    active_by_name = {
        server.name: server
        for server in servers
        if server.enabled
        and "gemini" in server.providers
        and server.name.lower() not in RESERVED_MCP_NAMES
    }

    for name in managed_names | set(active_by_name.keys()):
        if name.lower() in RESERVED_MCP_NAMES:
            continue
        if name in active_by_name:
            existing_servers[name] = _gemini_entry(active_by_name[name])
        else:
            existing_servers.pop(name, None)

    if updated == original and settings_path.exists():
        return False
    if not existing_servers and not settings_path.exists():
        return False

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(str(settings_path), updated)
    return True


def sync_codex_config_toml(
    config_path: Path | None,
    servers: list[SyncableMcpServer],
    managed_names: set[str],
) -> bool:
    if config_path is None:
        return False

    original = _load_toml_dict(config_path)
    if original is None:
        return False

    updated = copy.deepcopy(original)
    existing_servers = updated.get("mcp_servers")
    if not isinstance(existing_servers, dict):
        existing_servers = {}

    active_by_name = {
        server.name: server
        for server in servers
        if server.enabled
        and "codex" in server.providers
        and server.name.lower() not in RESERVED_MCP_NAMES
    }

    for name in managed_names | set(active_by_name.keys()):
        if name.lower() in RESERVED_MCP_NAMES:
            continue
        if name in active_by_name:
            existing_servers[name] = _codex_entry(active_by_name[name])
        else:
            existing_servers.pop(name, None)

    if existing_servers:
        updated["mcp_servers"] = existing_servers
    else:
        updated.pop("mcp_servers", None)

    if updated == original and config_path.exists():
        return False
    if not updated and not config_path.exists():
        return False

    _atomic_write_text(config_path, dump_toml(updated))
    return True


class ProviderMcpConfigWriter:
    def __init__(
        self,
        codex_config_path: Path | None = None,
        gemini_settings_path: Path | None = None,
        use_defaults: bool = True,
    ) -> None:
        self._codex_config_path = (
            codex_config_path
            if codex_config_path is not None
            else (default_codex_config_path() if use_defaults else None)
        )
        self._gemini_settings_path = (
            gemini_settings_path
            if gemini_settings_path is not None
            else (default_gemini_settings_path() if use_defaults else None)
        )

    def sync_project_claude(
        self,
        directory: str | Path,
        servers: list[SyncableMcpServer],
        managed_names: set[str],
    ) -> bool:
        return sync_claude_mcp_json(directory, servers, managed_names)

    def sync_codex(
        self,
        servers: list[SyncableMcpServer],
        managed_names: set[str],
    ) -> bool:
        return sync_codex_config_toml(self._codex_config_path, servers, managed_names)

    def sync_gemini(
        self,
        servers: list[SyncableMcpServer],
        managed_names: set[str],
    ) -> bool:
        return sync_gemini_settings_json(self._gemini_settings_path, servers, managed_names)
