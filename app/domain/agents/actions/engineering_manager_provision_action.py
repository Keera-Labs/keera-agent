import asyncio
import json

from app.ai import providers
from app.domain.agents.constants.engineering_manager import (
    DEFAULT_ENGINEERING_MANAGER_DIRECTORY,
    DEFAULT_ENGINEERING_MANAGER_INSTRUCTIONS,
    DEFAULT_ENGINEERING_MANAGER_NAME,
    ENGINEERING_MANAGER_AGENT_TYPE,
)
from app.domain.agents.repositories.engineering_manager_repository import (
    EngineeringManagerRepository,
)
from app.domain.settings.services.global_settings_service import read_global_settings
from app.models.Agent import Agent
from app.services.permissions.permission import read_default_permissions

_provision_lock = asyncio.Lock()


class EngineeringManagerProvisionAction:
    def __init__(self) -> None:
        self.repository = EngineeringManagerRepository()

    @staticmethod
    def prepare() -> "EngineeringManagerProvisionAction":
        return EngineeringManagerProvisionAction()

    async def handle(self) -> Agent:
        existing = await self.repository.find()
        if existing:
            return existing

        async with _provision_lock:
            existing = await self.repository.find()
            if existing:
                return existing

            settings = await read_global_settings()
            provider_slug = settings["default_provider"]
            models = settings["provider_models"].get(provider_slug) or list(
                providers.get(provider_slug).default_models
            )
            default_model = models[0]
            perms = read_default_permissions()

            return await Agent.create(
                {
                    "project_id": None,
                    "name": DEFAULT_ENGINEERING_MANAGER_NAME,
                    "slug": "engineering-manager",
                    "agent_type": ENGINEERING_MANAGER_AGENT_TYPE,
                    "provider": provider_slug,
                    "model": default_model,
                    "thinking_level": None,
                    "working_directory": DEFAULT_ENGINEERING_MANAGER_DIRECTORY,
                    "system_prompt": DEFAULT_ENGINEERING_MANAGER_INSTRUCTIONS,
                    "status": "idle",
                    "use_worktree": False,
                    "dangerously_skip_permissions": True,
                    "plan_mode": False,
                    "permissions_allow": json.dumps(perms.get("allow", [])),
                    "permissions_deny": json.dumps(perms.get("deny", [])),
                    "flags": json.dumps({}),
                }
            )
