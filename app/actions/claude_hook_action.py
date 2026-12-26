import json
import os
from urllib.parse import urlparse, urlunparse

from fastapi_startkit import Config

from app.services.claude_config_dir import claude_env
from app.services.relay_identity import AGENT_TOKEN_ENV
from app.utils.json_utils import atomic_write_json
from app.utils.process_env import user_env

_HOOK_TIMEOUT_SECONDS = 5
# URL paths that identify keera-managed Claude hooks.
_STOP_PATH = "/api/claude-stopped"
_AGENT_EVENT_PATH = "/api/agent-hook-events"
_RETIRED_HOOKS = [("UserPromptSubmit", "/api/claude-started")]

# Set in each agent's PTY and echoed back by its hooks, so an event can be attributed to
# the agent that raised it even when several agents share one project directory.
AGENT_ID_ENV = "KEERA_AGENT_ID"
AGENT_ID_HEADER = "X-Keera-Agent-Id"

CLAUDE_HOOK_ALLOWED_HOST = "127.0.0.1"


def hook_base_url() -> str:
    override = Config.get("fastapi.hook_url")
    if override:
        return override.rstrip("/")
    app_url = urlparse(Config.get("fastapi.app_url"))
    host = CLAUDE_HOOK_ALLOWED_HOST
    netloc = f"{host}:{app_url.port}" if app_url.port else host
    return urlunparse((app_url.scheme, netloc, app_url.path.rstrip("/"), "", "", ""))


def agent_env(
    agent_id: int,
    claude_config_dir: str | None = None,
    relay_token: str | None = None,
    extra_env: dict[str, str] | None = None,
) -> dict:
    env = {
        **user_env(),
        **claude_env(claude_config_dir),
        **(extra_env or {}),
        AGENT_ID_ENV: str(agent_id),
    }
    if relay_token:
        env[AGENT_TOKEN_ENV] = relay_token
    return env


class ClaudeHookAction:
    """Upsert keera-managed Claude hooks into a directory's .claude/settings.json.

    Writes the Stop hook, plus the agent-status hooks (AskUserQuestion,
    permission prompts, and the tool/prompt events that clear them), with
    loopback URLs from hook_base_url(), and removes retired keera hooks. All other settings keys and
    user-defined hooks are preserved; keera-managed hooks (matched by URL path)
    are updated in place, so the write is idempotent. execute() returns True only
    when the file actually changed.

    MCP server registration is intentionally out of scope — that lives in
    .mcp.json via McpSettingWriteAction (the mcp:sync command).

    Directory-scoped (not project-id-scoped like McpSettingWriteAction) because
    the same writer serves both project directories and the app's own root.
    """

    def __init__(self, directory: str):
        self.directory = directory

    @staticmethod
    def prepare(directory: str):
        return ClaudeHookAction(directory)

    def execute(self) -> bool:
        base_url = hook_base_url()

        settings_path = os.path.join(self.directory, ".claude", "settings.json")
        os.makedirs(os.path.dirname(settings_path), exist_ok=True)

        settings = self._load(settings_path)

        hooks: dict = settings.setdefault("hooks", {})
        changed = False
        for event, path, matcher, attributed in self._managed_hooks():
            desired = self._http_hook(f"{base_url}{path}", attributed)
            changed |= self._upsert_hook(hooks.setdefault(event, []), path, desired, matcher)
        for event, path in _RETIRED_HOOKS:
            changed |= self._remove_hook(hooks, event, path)

        if settings.get("defaultMode") != "acceptEdits":
            settings["defaultMode"] = "acceptEdits"
            changed = True

        if changed:
            atomic_write_json(settings_path, settings)
            print(f"[keera] Claude settings updated in {self.directory}/.claude/settings.json")

        return changed

    @staticmethod
    def _load(settings_path: str) -> dict:
        if os.path.exists(settings_path):
            try:
                with open(settings_path) as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                data = {}
            if isinstance(data, dict):
                return data
        return {}

    @staticmethod
    def _managed_hooks() -> list[tuple[str, str, str | None, bool]]:
        """(event, url path, matcher, sends the agent-id header) for every keera hook."""
        return [
            ("Stop", _STOP_PATH, None, True),
            ("UserPromptSubmit", _AGENT_EVENT_PATH, None, True),
            ("PreToolUse", _AGENT_EVENT_PATH, "AskUserQuestion", True),
            ("PostToolUse", _AGENT_EVENT_PATH, None, True),
            ("PermissionRequest", _AGENT_EVENT_PATH, None, True),
            ("Notification", _AGENT_EVENT_PATH, "permission_prompt|elicitation_dialog", True),
        ]

    @staticmethod
    def _http_hook(url: str, attributed: bool) -> dict:
        hook: dict = {"type": "http", "url": url, "timeout": _HOOK_TIMEOUT_SECONDS}
        if attributed:
            hook["headers"] = {AGENT_ID_HEADER: f"${AGENT_ID_ENV}"}
            hook["allowedEnvVars"] = [AGENT_ID_ENV]
        return hook

    @staticmethod
    def _upsert_hook(hook_list: list, path: str, desired: dict, matcher: str | None) -> bool:
        """Sync the keera hook matched by URL path to `desired`, else append it. True if changed."""
        for group in hook_list:
            for h in group.get("hooks", []):
                if urlparse(h.get("url", "")).path != path:
                    continue
                changed = h != desired
                if changed:
                    h.clear()
                    h.update(desired)
                if group.get("matcher") != matcher:
                    if matcher is None:
                        group.pop("matcher", None)
                    else:
                        group["matcher"] = matcher
                    changed = True
                return changed
        group: dict = {"matcher": matcher} if matcher else {}
        group["hooks"] = [dict(desired)]
        hook_list.append(group)
        return True

    @staticmethod
    def _remove_hook(hooks: dict, event: str, path: str) -> bool:
        hook_list = hooks.get(event, [])
        changed = False
        for group in list(hook_list):
            kept = [h for h in group.get("hooks", []) if urlparse(h.get("url", "")).path != path]
            if len(kept) == len(group.get("hooks", [])):
                continue
            changed = True
            if kept:
                group["hooks"] = kept
            else:
                hook_list.remove(group)
        if changed and not hook_list:
            hooks.pop(event)
        return changed
