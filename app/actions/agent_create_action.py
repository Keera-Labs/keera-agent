import datetime
import json as _json

from fastapi_startkit.support import Str

from app.actions.agent_status_action import broadcast_sidebar_agent_change, utc_now
from app.actions.provider_distribution_action import ProviderDistributionAction
from app.models.Agent import Agent
from app.requests.agent_requests import AgentStoreRequest


class AgentCreateAction:
    def __init__(self, project_id, request: AgentStoreRequest):
        self.request = request
        self.project_id = project_id

    @staticmethod
    def prepare(project_id: int, request: AgentStoreRequest):
        return AgentCreateAction(project_id=project_id, request=request)

    @staticmethod
    async def resolve_provider(project_id: int, request: AgentStoreRequest, settings: dict) -> None:
        default_provider = settings["default_provider"]
        enabled = settings.get("provider_enabled", {})
        if "provider" not in request.model_fields_set or request.provider == "auto":
            request.provider = await AgentCreateAction._unspecified_provider(
                project_id, request, settings
            )
        elif (
            settings.get("enforce_default_provider", False) and request.provider != default_provider
        ):
            raise ValueError(
                f"Provider {request.provider} is not allowed: settings enforce default provider "
                f"{default_provider}"
            )
        elif not enabled.get(request.provider, True):
            raise ValueError(f"Provider {request.provider} is disabled in settings")

    @staticmethod
    async def _unspecified_provider(
        project_id: int, request: AgentStoreRequest, settings: dict
    ) -> str:
        if settings.get("enforce_default_provider", False):
            return settings["default_provider"]
        mode = settings.get("provider_distribution", "default")
        enabled = settings.get("provider_enabled", {})
        if mode == "even":
            candidates = [
                slug for slug in settings["distribution_providers"] if enabled.get(slug, True)
            ]
            if not candidates:
                return settings["default_provider"]
            return await ProviderDistributionAction(project_id, candidates).execute()
        if mode == "auto":
            complexity = (
                request.complexity.value
                if hasattr(request.complexity, "value")
                else str(request.complexity)
            )
            provider_models = settings.get("provider_models", {})
            complexity_models = settings.get("complexity_models", {})
            candidates = [
                slug
                for slug, models in provider_models.items()
                if enabled.get(slug, True)
                and complexity_models.get(slug, {}).get(complexity) in models
            ]
            if not candidates:
                return settings["default_provider"]
            return await ProviderDistributionAction(project_id, candidates).execute()
        return settings["default_provider"]

    async def execute(self) -> Agent:
        from app.controllers.agent_controller import _default_permissions
        from app.controllers.global_settings_controller import (
            complexity_model,
            complexity_thinking_level,
            read_global_settings,
        )
        from app.utils.system_prompts import default_system_prompt

        # Enforce per-project agent limit
        settings = await read_global_settings()
        limit = int(settings.get("max_agents_per_project", 10))
        count = await Agent.where("project_id", self.project_id).where_null("deleted_at").count()
        if count >= limit:
            raise ValueError(
                f"Agent limit ({limit}) reached for this project. "
                "Delete an existing agent before adding a new one."
            )

        req = self.request
        await self.resolve_provider(self.project_id, req, settings)
        if req.thinking_level is not None:
            from app.controllers.global_settings_controller import thinking_level_error

            thinking_err = thinking_level_error(req.provider, req.thinking_level)
            if thinking_err:
                raise ValueError(thinking_err)

        provider_models = settings.get("provider_models", {})
        available_models = provider_models.get(req.provider, [])
        model = req.model or await complexity_model(req.provider, req.complexity)
        if model not in available_models:
            raise ValueError(f"Model '{model or ''}' is not configured for {req.provider}")
        thinking_level = (
            req.thinking_level
            if "thinking_level" in req.model_fields_set
            else await complexity_thinking_level(req.provider, req.complexity)
        )

        # Resolve system prompt: caller value wins, fall back to type default
        system_prompt = (req.system_prompt or "").strip() or default_system_prompt(req.agent_type)

        # Promote dangerously_skip_permissions / plan_mode out of the flags dict
        # (older frontend nests them) so they live in their own columns instead.
        flags = dict(req.flags or {})
        flags.pop("dangerously_skip_permissions", None)
        dsp = bool(req.dangerously_skip_permissions)

        # plan_mode is column-authoritative and defaults to off — including for
        # the PM, which must stay writable to coordinate the team. Honour an
        # explicit top-level value, fall back to a legacy nested flags.plan_mode,
        # and never leave it in flags (a second, divergent source of truth).
        plan_mode = req.plan_mode
        if plan_mode is None:
            plan_mode = bool(flags.pop("plan_mode", False))
        else:
            flags.pop("plan_mode", None)

        perms_allow, perms_deny = _default_permissions()

        # Every other writer of updated_at (agent_pause_controller,
        # agent_hook_event_controller, claude_hook_controller) stamps it in UTC via
        # utc_now(); match that here instead of the server's local time.
        now = utc_now()

        record = {
            "project_id": self.project_id,
            "name": req.name.strip(),
            "slug": f"{Str.slugify(req.name)}-{int(datetime.datetime.now().timestamp())}",
            "agent_type": req.agent_type,
            "description": req.description,
            "provider": req.provider,
            "model": model,
            "thinking_level": thinking_level,
            "system_prompt": system_prompt,
            "task_id": req.task_id,
            "permissions_allow": perms_allow,
            "permissions_deny": perms_deny,
            "flags": _json.dumps(flags),
            "dangerously_skip_permissions": dsp,
            "plan_mode": bool(plan_mode),
            "use_worktree": req.agent_type != "pm",
            "status": "idle",
            "has_session": False,
            "created_at": now,
            "updated_at": now,
        }
        if req.orchestrator_id is not None:
            record["orchestrator_id"] = req.orchestrator_id

        agent = await Agent.create(record)
        await broadcast_sidebar_agent_change(agent)
        return agent
