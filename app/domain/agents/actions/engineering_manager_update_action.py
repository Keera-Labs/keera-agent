import asyncio
import os

from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.domain.agents.data.engineering_manager_contracts import (
    SessionStopper,
    WorkspaceDirectorySyncer,
)
from app.domain.agents.exceptions import EngineeringManagerValidationError
from app.domain.settings.services.global_settings_service import (
    provider_model_is_configured,
    thinking_level_error,
)
from app.models.Agent import Agent

_RESTART_TRIGGER_FIELDS = (
    "working_directory",
    "system_prompt",
    "provider",
    "model",
    "thinking_level",
    "dangerously_skip_permissions",
)


class EngineeringManagerUpdateAction:
    def __init__(
        self,
        changes: dict,
        create_directory: bool = False,
        session_stopper: SessionStopper | None = None,
        directory_syncer: WorkspaceDirectorySyncer | None = None,
    ) -> None:
        self.changes = changes
        self.create_directory = create_directory
        self.session_stopper = session_stopper
        self.directory_syncer = directory_syncer

    @staticmethod
    def prepare(
        changes: dict,
        create_directory: bool = False,
        session_stopper: SessionStopper | None = None,
        directory_syncer: WorkspaceDirectorySyncer | None = None,
    ) -> "EngineeringManagerUpdateAction":
        return EngineeringManagerUpdateAction(
            changes=changes,
            create_directory=create_directory,
            session_stopper=session_stopper,
            directory_syncer=directory_syncer,
        )

    async def handle(self) -> Agent:
        agent = await EngineeringManagerProvisionAction.prepare().handle()
        update_data: dict = {}

        if "working_directory" in self.changes:
            raw_dir = (self.changes["working_directory"] or "").strip()
            if not raw_dir:
                raise EngineeringManagerValidationError("Working directory is required.")
            expanded = os.path.expanduser(raw_dir)
            if not os.path.isabs(expanded):
                raise EngineeringManagerValidationError(
                    "Working directory must be an absolute path."
                )
            if os.path.exists(expanded) and not os.path.isdir(expanded):
                raise EngineeringManagerValidationError(
                    "Working directory path points to a file, not a directory."
                )
            if not os.path.isdir(expanded):
                if not self.create_directory:
                    raise EngineeringManagerValidationError("Working directory does not exist.")
                try:
                    await asyncio.to_thread(os.makedirs, expanded, exist_ok=True)
                except OSError as exc:
                    raise EngineeringManagerValidationError(
                        "Unable to create working directory."
                    ) from exc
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
        if directory and self.directory_syncer is not None:
            expanded_dir = os.path.expanduser(directory)
            if os.path.isdir(expanded_dir):
                try:
                    await asyncio.to_thread(self.directory_syncer.sync, expanded_dir)
                except OSError as exc:
                    raise EngineeringManagerValidationError(
                        "Unable to sync configuration in working directory."
                    ) from exc

        if restart_needed and getattr(agent, "session_id", None):
            if self.session_stopper is not None:
                await self.session_stopper.stop(agent.session_id)
            await Agent.where("id", agent.id).update({"session_id": None, "status": "idle"})
            agent = await Agent.find_or_fail(agent.id)

        return agent
