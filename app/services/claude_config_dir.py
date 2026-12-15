import os
import shutil
from pathlib import Path

from app.domain.settings.services.global_settings_service import (
    DEFAULT_SETTINGS,
    read_global_settings,
)
from app.models.Workspace import Workspace

CONFIG_DIR_ENV = "CLAUDE_CONFIG_DIR"
CODEX_HOME_ENV = "CODEX_HOME"
GEMINI_CLI_HOME_ENV = "GEMINI_CLI_HOME"
PER_AGENT_CLAUDE_STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage" / "claude"
_UNSET = object()

_CLAUDE_SHARED_ENTRIES = (
    ".credentials.json",
    "settings.json",
    "CLAUDE.md",
    "commands",
    "skills",
    "agents",
    "keybindings.json",
)


def expand_config_dir(value: str | None) -> str | None:
    value = (value or "").strip()
    return os.path.expanduser(value) if value else None


def default_config_dir() -> str:
    return os.path.expanduser(os.environ.get(CONFIG_DIR_ENV) or os.path.join("~", ".claude"))


def claude_env(config_dir: str | None) -> dict:
    return {CONFIG_DIR_ENV: config_dir} if config_dir else {}


def _custom_global_config_dir(settings: dict, provider_slug: str) -> str | None:
    configured = (settings.get("provider_config_dirs") or {}).get(provider_slug)
    default_dir = DEFAULT_SETTINGS["provider_config_dirs"].get(provider_slug)
    expanded = expand_config_dir(configured)
    expanded_default = expand_config_dir(default_dir)
    if not expanded or expanded == expanded_default:
        return None
    return expanded


def _per_agent_claude_storage_root(storage: Path | None = None) -> Path:
    return storage or PER_AGENT_CLAUDE_STORAGE_DIR


def ensure_per_agent_claude_config_dir(
    agent_id: int, base_dir: str | None = None, storage: Path | None = None
) -> str:
    root = _per_agent_claude_storage_root(storage)
    target_dir = root / f"agent-{agent_id}"
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    source = Path(base_dir or default_config_dir())
    if source.is_dir():
        for name in _CLAUDE_SHARED_ENTRIES:
            original = source / name
            target = target_dir / name
            if original.exists() and not target.exists() and not target.is_symlink():
                target.symlink_to(original.resolve(), target_is_directory=original.is_dir())
    return str(target_dir)


def cleanup_per_agent_claude_config_dir(agent_id: int, storage: Path | None = None) -> bool:
    target_dir = _per_agent_claude_storage_root(storage) / f"agent-{agent_id}"
    if not target_dir.exists() and not target_dir.is_symlink():
        return False
    if target_dir.is_symlink():
        target_dir.unlink()
        return True
    shutil.rmtree(target_dir)
    return True


async def project_config_dir(project) -> str | None:
    workspace_id = getattr(project, "workspace_id", None) if project else None
    if not workspace_id:
        return None
    workspace = await Workspace.find(workspace_id)
    return expand_config_dir(workspace.claude_config_dir) if workspace else None


async def agent_config_dir(agent, project) -> str | None:
    if getattr(agent, "provider", None) != "claude":
        return None
    resolved = await project_config_dir(project)
    settings = await read_global_settings()
    if resolved is None:
        resolved = _custom_global_config_dir(settings, "claude")
    if settings.get("claude_separate_config_per_agent", False):
        return ensure_per_agent_claude_config_dir(agent.id, base_dir=resolved)
    return resolved


async def provider_config_env(
    agent, project, resolved_claude_dir: str | None | object = _UNSET
) -> dict[str, str]:
    provider = getattr(agent, "provider", None)
    if provider == "claude":
        config_dir = (
            await agent_config_dir(agent, project)
            if resolved_claude_dir is _UNSET
            else resolved_claude_dir
        )
        return claude_env(config_dir)
    settings = await read_global_settings()
    if provider == "codex":
        custom = _custom_global_config_dir(settings, "codex")
        return {CODEX_HOME_ENV: custom} if custom else {}
    if provider == "gemini":
        custom = _custom_global_config_dir(settings, "gemini")
        return {GEMINI_CLI_HOME_ENV: custom} if custom else {}
    return {}


async def all_config_dirs() -> list[str]:
    dirs = [default_config_dir()]
    for workspace in await Workspace.where_not_null("claude_config_dir").get():
        expanded = expand_config_dir(workspace.claude_config_dir)
        if expanded and expanded not in dirs:
            dirs.append(expanded)
    return dirs
