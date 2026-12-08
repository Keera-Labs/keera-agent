from fastapi_startkit.jsonapi import JsonResource

from app.actions.agent_health_action import has_live_session
from app.domain.agents.constants.engineering_manager import DEFAULT_ENGINEERING_MANAGER_DIRECTORY
from app.models.Agent import Agent


class EngineeringManagerResource(JsonResource[Agent]):
    type = "engineering_manager"

    def to_attributes(self) -> dict:
        agent = self.model
        return {
            "id": agent.id,
            "name": agent.name,
            "agent_type": getattr(agent, "agent_type", "engineering_manager"),
            "provider": getattr(agent, "provider", None) or "claude",
            "model": agent.model,
            "thinking_level": getattr(agent, "thinking_level", None),
            "working_directory": getattr(agent, "working_directory", None)
            or DEFAULT_ENGINEERING_MANAGER_DIRECTORY,
            "system_prompt": agent.system_prompt or "",
            "status": getattr(agent, "status", "idle") or "idle",
            "attention_kind": getattr(agent, "attention_kind", None),
            "attention_prompt": getattr(agent, "attention_prompt", None),
            "dangerously_skip_permissions": bool(
                getattr(agent, "dangerously_skip_permissions", True)
            ),
            "has_session": bool(getattr(agent, "has_session", False)),
            "session_id": getattr(agent, "session_id", None),
            "is_live": has_live_session(agent),
            "updated_at": str(agent.updated_at) if getattr(agent, "updated_at", None) else None,
        }
