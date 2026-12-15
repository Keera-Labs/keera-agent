import datetime
import json
from typing import Any

from app.domain.settings.constants.general_settings import (
    DEFAULT_GENERAL_SETTINGS,
    DEFAULT_NOTIFY_ON,
    EXPORTABLE_SETTINGS_KEYS,
    GENERAL_SETTINGS_KEY,
    IDLE_STOP_OPTIONS,
    NOTIFY_EVENT_KEYS,
    ON_AGENT_QUESTION_OPTIONS,
    ON_LAUNCH_OPTIONS,
    app_version,
)
from app.models.GlobalSettings import GlobalSettings


def merge_general_settings(saved: dict[str, Any] | None) -> dict[str, Any]:
    merged: dict[str, Any] = {
        **DEFAULT_GENERAL_SETTINGS,
        "notify_on": dict(DEFAULT_NOTIFY_ON),
    }
    if not isinstance(saved, dict):
        return merged

    if saved.get("on_launch") in ON_LAUNCH_OPTIONS:
        merged["on_launch"] = saved["on_launch"]
    if isinstance(saved.get("restore_sessions"), bool):
        merged["restore_sessions"] = saved["restore_sessions"]
    max_agents = saved.get("max_agents_running")
    if isinstance(max_agents, int) and not isinstance(max_agents, bool) and 1 <= max_agents <= 100:
        merged["max_agents_running"] = max_agents
    if saved.get("on_agent_question") in ON_AGENT_QUESTION_OPTIONS:
        merged["on_agent_question"] = saved["on_agent_question"]
    if saved.get("idle_stop_minutes") in IDLE_STOP_OPTIONS:
        merged["idle_stop_minutes"] = saved["idle_stop_minutes"]
    if isinstance(saved.get("notify_on"), dict):
        for key in NOTIFY_EVENT_KEYS:
            value = saved["notify_on"].get(key)
            if isinstance(value, bool):
                merged["notify_on"][key] = value
    if isinstance(saved.get("notification_sound"), bool):
        merged["notification_sound"] = saved["notification_sound"]
    if isinstance(saved.get("projects_folder"), str) and saved["projects_folder"].strip():
        merged["projects_folder"] = saved["projects_folder"].strip()
    if isinstance(saved.get("default_base_branch"), str) and saved["default_base_branch"].strip():
        merged["default_base_branch"] = saved["default_base_branch"].strip()
    if isinstance(saved.get("auto_clean_worktrees"), bool):
        merged["auto_clean_worktrees"] = saved["auto_clean_worktrees"]

    return merged


def _parse_stored_value(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return raw


class GeneralSettingsRepository:
    async def stored_general(self) -> dict[str, Any]:
        row = await GlobalSettings.where("key", GENERAL_SETTINGS_KEY).first()
        if not row:
            return merge_general_settings(None)
        parsed = _parse_stored_value(row.value)
        return merge_general_settings(parsed if isinstance(parsed, dict) else None)

    async def current(self) -> dict[str, Any]:
        settings = await self.stored_general()
        return {**settings, "app_version": app_version()}

    async def export_all(self) -> dict[str, Any]:
        settings: dict[str, Any] = {}
        for key in sorted(EXPORTABLE_SETTINGS_KEYS):
            if key == GENERAL_SETTINGS_KEY:
                settings[key] = await self.stored_general()
            else:
                row = await GlobalSettings.where("key", key).first()
                if row:
                    settings[key] = _parse_stored_value(row.value)
        return {
            "version": 1,
            "exported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "settings": settings,
        }
