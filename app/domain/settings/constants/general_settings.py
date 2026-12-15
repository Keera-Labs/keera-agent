from importlib.metadata import PackageNotFoundError, version
from typing import Any

GENERAL_SETTINGS_KEY = "general"
EXPORTABLE_SETTINGS_KEYS: frozenset[str] = frozenset({GENERAL_SETTINGS_KEY})

ON_LAUNCH_OPTIONS = ("last_workspace", "tasks", "inbox")
ON_AGENT_QUESTION_OPTIONS = ("wait", "continue_30m")
IDLE_STOP_OPTIONS = ("15", "30", "never")
NOTIFY_EVENT_KEYS = ("agent_asks", "task_done", "task_failed", "pr_ready")

DEFAULT_NOTIFY_ON: dict[str, bool] = {
    "agent_asks": True,
    "task_done": True,
    "task_failed": True,
    "pr_ready": False,
}

DEFAULT_GENERAL_SETTINGS: dict[str, Any] = {
    "on_launch": "last_workspace",
    "restore_sessions": True,
    "max_agents_running": 3,
    "on_agent_question": "wait",
    "idle_stop_minutes": "30",
    "notify_on": dict(DEFAULT_NOTIFY_ON),
    "notification_sound": True,
    "projects_folder": "~/code",
    "default_base_branch": "main",
    "auto_clean_worktrees": True,
}


def app_version() -> str:
    try:
        return version("keera-agent")
    except PackageNotFoundError:
        return "0.1.0"
