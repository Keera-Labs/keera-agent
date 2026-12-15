from typing import Optional

from pydantic import BaseModel, field_validator, model_validator

from app.constant.agent_types import ALLOWED_AGENT_TYPES
from app.constant.complexity import TaskComplexity


def _validate_thinking_level(provider: str, level: Optional[str]) -> None:
    from app.controllers.global_settings_controller import thinking_level_error

    error = thinking_level_error(provider, level)
    if error:
        raise ValueError(error)


class AgentStoreRequest(BaseModel):
    """Input model for AgentCreateAction — covers all agent-creation paths."""

    name: str
    agent_type: str = "software_engineer"
    description: Optional[str] = None
    provider: str = "codex"
    model: Optional[str] = None
    thinking_level: Optional[str] = None
    system_prompt: Optional[str] = None
    flags: dict = {}
    dangerously_skip_permissions: bool = True
    plan_mode: Optional[bool] = None  # None → defaults to False (only on when explicitly set)
    task_id: Optional[int] = None
    orchestrator_id: Optional[int] = None
    # Transient field (not stored): initial message to send after creation.
    message: Optional[str] = None
    complexity: TaskComplexity

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v: str, info) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError(f"{info.field_name} must not be empty")
        return v

    @field_validator("complexity", mode="before")
    @classmethod
    def _coerce_auto_complexity(cls, value):
        if isinstance(value, str) and value.strip().lower() == "auto":
            return TaskComplexity.MEDIUM
        return value

    @model_validator(mode="after")
    def _complexity_selects_model(self):
        if "provider" not in self.model_fields_set or self.provider == "auto":
            self.model = None
        return self

    @model_validator(mode="after")
    def _thinking_level_supported(self):
        if self.provider != "auto":
            _validate_thinking_level(self.provider, self.thinking_level)
        return self

    @field_validator("provider")
    @classmethod
    def _known_provider(cls, value: str) -> str:
        if value == "auto":
            return value
        from app.ai import providers

        providers.get(value)
        return value

    @field_validator("model")
    @classmethod
    def _model_not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("model must not be empty")
        return value.strip() if value is not None else value

    @field_validator("agent_type")
    @classmethod
    def _known_agent_type(cls, v: str) -> str:
        if v not in ALLOWED_AGENT_TYPES:
            raise ValueError(f"invalid agent_type; allowed: {sorted(ALLOWED_AGENT_TYPES)}")
        return v


class AgentUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    thinking_level: Optional[str] = None
    system_prompt: Optional[str] = None
    agent_type: Optional[str] = None
    flags: Optional[dict] = None
    dangerously_skip_permissions: Optional[bool] = None
    plan_mode: Optional[bool] = None

    @field_validator("name", "model")
    @classmethod
    def _not_blank_if_set(cls, v: Optional[str], info) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError(f"{info.field_name} must not be empty")
        return v

    @field_validator("agent_type")
    @classmethod
    def _known_agent_type_if_set(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ALLOWED_AGENT_TYPES:
            raise ValueError(f"invalid agent_type; allowed: {sorted(ALLOWED_AGENT_TYPES)}")
        return v

    @field_validator("provider")
    @classmethod
    def _known_provider_if_set(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            from app.ai import providers

            providers.get(value)
        return value
