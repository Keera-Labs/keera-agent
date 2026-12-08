import os

from app.actions.claude_hook_action import ClaudeHookAction
from app.actions.mcp_setting_write_action import sync_global_mcp_config
from app.controllers.agent_controller import stop_agent_session
from app.controllers.global_settings_controller import (
    provider_model_is_configured,
    thinking_level_error,
)
from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.domain.agents.exceptions import EngineeringManagerValidationError
from app.models.Agent import Agent

_RESTART_TRIGGER_FIELDS = (
    "working_directory",
    "provider",
    "model",
    "thinking_level",
    "dangerously_skip_permissions",
)


class EngineeringManagerUpdateAction:
    def __init__(self, changes: dict, create_directory: bool = False) -> None:
        self.changes = changes
        self.create_directory = create_directory

    @staticmethod
    def prepare(changes: dict, create_directory: bool = False) -> "EngineeringManagerUpdateAction":
        return EngineeringManagerUpdateAction(changes=changes, create_directory=create_directory)

    async def handle(self) -> Agent:
        agent = await EngineeringManagerProvisionAction.prepare().handle()
        update_data: dict = {}

        if "working_directory" in self.changes:
            raw_dir = (self.changes["working_directory"] or "").strip()
            if not raw_dir:
                raise EngineeringManagerValidationError("Working directory is required.")
            expanded = os.path.expanduser(raw_dir)
            if os.path.exists(expanded) and not os.path.isdir(expanded):
                raise EngineeringManagerValidationError(
                    "Working directory path points to a file, not a directory."
                )
            if self.create_directory:
                os.makedirs(expanded, exist_ok=True)
            update_data["working_directory"] = raw_dir

        if "system_prompt" in self.changes:
            update_data["system_prompt"] = self.changes["system_prompt"] or ""

        if "dangerously_skip_permissions" in self.changes:
            update_data["dangerously_skip_permissions"] = bool(
                self.changes["dangerously_skip_permissions"]
            )

        provider = self.changes.get("provider", getattr(agent, "provider", None) or "claude")
        model = self.changes.get("model", agent.model)
        if "provider" in self.changes or "model" in self.changes:
            if not await provider_model_is_configured(provider, model):
                raise EngineeringManagerValidationError(
                    f"Model '{model}' is not configured for {provider}."
                )
            update_data["provider"] = provider
            update_data["model"] = model

        if "thinking_level" in self.changes:
            error = thinking_level_error(provider, self.changes["thinking_level"])
            if error:
                raise EngineeringManagerValidationError(error)
            update_data["thinking_level"] = self.changes["thinking_level"]
        elif "provider" in self.changes and thinking_level_error(
            provider, getattr(agent, "thinking_level", None)
        ):
            update_data["thinking_level"] = None

        restart_needed = any(
            field in update_data and update_data[field] != getattr(agent, field, None)
            for field in _RESTART_TRIGGER_FIELDS
        )

        if update_data:
            await Agent.where("id", agent.id).update(update_data)
            agent = await Agent.find_or_fail(agent.id)

        directory = getattr(agent, "working_directory", None)
        if directory:
            expanded_dir = os.path.expanduser(directory)
            if os.path.isdir(expanded_dir):
                sync_global_mcp_config(expanded_dir)
                ClaudeHookAction.prepare(expanded_dir).execute()

        if restart_needed and getattr(agent, "session_id", None):
            await stop_agent_session(agent.session_id)
            await Agent.where("id", agent.id).update({"session_id": None})
            agent = await Agent.find_or_fail(agent.id)

        return agent
