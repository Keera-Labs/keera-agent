from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.settings.constants.general_settings import (
    EXPORTABLE_SETTINGS_KEYS,
    GENERAL_SETTINGS_KEY,
)


class NotifyOnUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_asks: bool | None = None
    task_done: bool | None = None
    task_failed: bool | None = None
    pr_ready: bool | None = None

    @field_validator("*", mode="before")
    @classmethod
    def reject_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Value must not be null")
        return value


class GeneralSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on_launch: Literal["last_workspace", "tasks", "inbox"] | None = None
    restore_sessions: bool | None = None
    max_agents_running: int | None = Field(default=None, ge=1, le=100)
    on_agent_question: Literal["wait", "continue_30m"] | None = None
    idle_stop_minutes: Literal["15", "30", "never"] | None = None
    notify_on: NotifyOnUpdateRequest | None = None
    notification_sound: bool | None = None
    projects_folder: str | None = None
    default_base_branch: str | None = None
    auto_clean_worktrees: bool | None = None

    @field_validator("*", mode="before")
    @classmethod
    def reject_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Value must not be null")
        return value

    @field_validator("projects_folder", "default_base_branch")
    @classmethod
    def non_empty_trimmed(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be empty")
        return cleaned


class SettingsImportRequest(BaseModel):
    settings: dict[str, Any]

    @field_validator("settings")
    @classmethod
    def validate_settings(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("settings must not be empty")
        disallowed_keys = sorted(
            str(key)
            for key in value
            if not isinstance(key, str) or key not in EXPORTABLE_SETTINGS_KEYS
        )
        if disallowed_keys:
            raise ValueError(f"Unsupported settings keys: {', '.join(disallowed_keys)}")
        if GENERAL_SETTINGS_KEY in value:
            general_val = value[GENERAL_SETTINGS_KEY]
            if not isinstance(general_val, dict):
                raise ValueError("general settings must be an object")
            GeneralSettingsUpdateRequest.model_validate(general_val)
        return value
