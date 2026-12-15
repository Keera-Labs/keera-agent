from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


class TerminalProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    glyph: str
    command: str
    args: list[str] = []


class TerminalEnvVarRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    value: str


class TerminalSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_shell: str | None = None
    custom_shell_path: str | None = None
    custom_shell_args: list[str] | None = None
    track_commands: bool | None = None
    default_profile: str | None = None
    profiles: list[TerminalProfileRequest] | None = None
    external_terminal: str | None = None
    env: list[TerminalEnvVarRequest] | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_explicit_nulls(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for key, value in data.items():
                if value is None:
                    raise ValueError(f"{key} must not be null.")
        return data
