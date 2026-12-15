import asyncio

from fastapi import Request
from fastapi.responses import JSONResponse

from app.ai import providers
from app.constant.complexity import TaskComplexity
from app.domain.settings.services.global_settings_service import (
    DEFAULT_SETTINGS,
    PROVIDER_DISTRIBUTION_MODES,
    complexity_model,
    complexity_thinking_level,
    provider_model_is_configured,
    read_global_settings,
    thinking_level_error,
    write_global_setting,
)
from app.infrastructure.ai.cli_status import attach_cli_status
from app.requests.global_settings_request import GlobalSettingsUpdateRequest

__all__ = [
    "DEFAULT_SETTINGS",
    "PROVIDER_DISTRIBUTION_MODES",
    "complexity_model",
    "complexity_thinking_level",
    "provider_model_is_configured",
    "read_global_settings",
    "thinking_level_error",
    "write_global_setting",
    "get_global_settings",
    "update_global_settings",
]


async def get_global_settings(request: Request):
    return JSONResponse(await asyncio.to_thread(attach_cli_status, await read_global_settings()))


async def update_global_settings(body: GlobalSettingsUpdateRequest):
    body = body.model_dump(exclude_unset=True)
    current = await read_global_settings()
    known = {provider.slug for provider in providers.all()}
    pending: dict = {}

    if "max_agents_per_project" in body:
        val = body["max_agents_per_project"]
        if not isinstance(val, int) or isinstance(val, bool) or val < 1 or val > 100:
            return JSONResponse(
                {"error": "max_agents_per_project must be an integer between 1 and 100"},
                status_code=422,
            )
        pending["max_agents_per_project"] = val

    if "provider_models" in body:
        configured = body["provider_models"]
        if (
            not isinstance(configured, dict)
            or not set(configured).issubset(known)
            or not {"codex", "claude"}.issubset(configured)
        ):
            return JSONResponse(
                {"error": "provider_models must define every registered provider"}, status_code=422
            )
        normalized: dict[str, list[str]] = dict(current["provider_models"])
        for slug, models in configured.items():
            if not isinstance(models, list):
                return JSONResponse({"error": f"Models for {slug} must be a list"}, status_code=422)
            cleaned = list(
                dict.fromkeys(
                    model.strip() for model in models if isinstance(model, str) and model.strip()
                )
            )
            if not cleaned:
                return JSONResponse(
                    {"error": f"Add at least one model for {slug}"}, status_code=422
                )
            normalized[slug] = cleaned
        pending["provider_models"] = normalized

    if "default_provider" in body:
        if body["default_provider"] not in known:
            return JSONResponse(
                {"error": "default_provider is not a registered provider"}, status_code=422
            )
        pending["default_provider"] = body["default_provider"]

    if "enforce_default_provider" in body:
        if not isinstance(body["enforce_default_provider"], bool):
            return JSONResponse(
                {"error": "enforce_default_provider must be a boolean"}, status_code=422
            )
        pending["enforce_default_provider"] = body["enforce_default_provider"]

    if body.get("provider_distribution") is not None:
        pending["provider_distribution"] = body["provider_distribution"]

    if body.get("distribution_providers") is not None:
        unknown = [slug for slug in body["distribution_providers"] if slug not in known]
        if unknown:
            return JSONResponse(
                {"error": f"Unknown provider '{unknown[0]}' in distribution_providers"},
                status_code=422,
            )
        pending["distribution_providers"] = list(dict.fromkeys(body["distribution_providers"]))

    if "provider_enabled" in body:
        enabled_error, merged_enabled = _validate_provider_enabled(
            body["provider_enabled"], current["provider_enabled"], known
        )
        if enabled_error:
            return JSONResponse({"error": enabled_error}, status_code=422)
        pending["provider_enabled"] = merged_enabled

    if {"provider_enabled", "default_provider"} & set(pending):
        merged_default = pending.get("default_provider", current["default_provider"])
        merged_enabled = pending.get("provider_enabled", current["provider_enabled"])
        if not any(merged_enabled.values()):
            return JSONResponse(
                {"error": "At least one provider must remain enabled"}, status_code=422
            )
        if not merged_enabled.get(merged_default, True):
            return JSONResponse(
                {"error": f"Default provider '{merged_default}' must be enabled"},
                status_code=422,
            )

    if "provider_config_dirs" in body:
        dirs_error, merged_dirs = _validate_provider_config_dirs(
            body["provider_config_dirs"], current["provider_config_dirs"], known
        )
        if dirs_error:
            return JSONResponse({"error": dirs_error}, status_code=422)
        pending["provider_config_dirs"] = merged_dirs

    if "claude_separate_config_per_agent" in body:
        if not isinstance(body["claude_separate_config_per_agent"], bool):
            return JSONResponse(
                {"error": "claude_separate_config_per_agent must be a boolean"}, status_code=422
            )
        pending["claude_separate_config_per_agent"] = body["claude_separate_config_per_agent"]

    if {"provider_distribution", "distribution_providers", "enforce_default_provider"} & set(
        pending
    ):
        error = _distribution_error({**current, **pending})
        if error:
            return JSONResponse({"error": error}, status_code=422)

    if "complexity_models" in body:
        provider_models = pending.get("provider_models") or current["provider_models"]
        error = _complexity_models_error(body["complexity_models"], provider_models)
        if error:
            return JSONResponse({"error": error}, status_code=422)
        pending["complexity_models"] = body["complexity_models"]

    if "complexity_thinking_levels" in body:
        error = _complexity_thinking_levels_error(body["complexity_thinking_levels"])
        if error:
            return JSONResponse({"error": error}, status_code=422)
        pending["complexity_thinking_levels"] = body["complexity_thinking_levels"]

    for key, value in pending.items():
        await write_global_setting(key, value)

    return JSONResponse(await asyncio.to_thread(attach_cli_status, await read_global_settings()))


def _validate_provider_enabled(
    value, current: dict[str, bool], known: set[str]
) -> tuple[str | None, dict[str, bool]]:
    if not isinstance(value, dict):
        return "provider_enabled must map provider slugs to booleans", {}
    merged = dict(current)
    for slug, enabled in value.items():
        if slug not in known:
            return f"Unknown provider '{slug}' in provider_enabled", {}
        if not isinstance(enabled, bool):
            return f"provider_enabled for '{slug}' must be a boolean", {}
        merged[slug] = enabled
    return None, merged


def _validate_provider_config_dirs(
    value, current: dict[str, str], known: set[str]
) -> tuple[str | None, dict[str, str]]:
    if not isinstance(value, dict):
        return "provider_config_dirs must map provider slugs to folder paths", {}
    merged = dict(current)
    for slug, folder in value.items():
        if slug not in known:
            return f"Unknown provider '{slug}' in provider_config_dirs", {}
        if not isinstance(folder, str):
            return f"provider_config_dirs for '{slug}' must be a string", {}
        cleaned = folder.strip()
        merged[slug] = cleaned or DEFAULT_SETTINGS["provider_config_dirs"][slug]
    return None, merged


def _distribution_error(settings: dict) -> str | None:
    if settings["provider_distribution"] != "even":
        return None
    if not settings["distribution_providers"]:
        return "Select at least one provider to distribute agents across"
    if settings["enforce_default_provider"]:
        return "Distributing evenly cannot be combined with enforcing the default provider"
    return None


def _complexity_models_error(value, provider_models: dict[str, list[str]]) -> str | None:
    if not isinstance(value, dict):
        return "complexity_models must map each provider to its easy/medium/hard models"
    tiers = {complexity.value for complexity in TaskComplexity}
    for slug, chosen in value.items():
        if slug not in provider_models:
            return f"Unknown provider '{slug}' in complexity_models"
        if not isinstance(chosen, dict) or set(chosen) != tiers:
            return f"complexity_models for {slug} must set easy, medium and hard"
        for complexity, model in chosen.items():
            if model not in provider_models[slug]:
                return f"Model '{model}' is not configured for {slug} ({complexity})"
    return None


def _complexity_thinking_levels_error(value) -> str | None:
    if not isinstance(value, dict):
        return "complexity_thinking_levels must map each provider to its easy/medium/hard levels"
    tiers = {complexity.value for complexity in TaskComplexity}
    known = {provider.slug for provider in providers.all()}
    for slug, chosen in value.items():
        if slug not in known:
            return f"Unknown provider '{slug}' in complexity_thinking_levels"
        if not isinstance(chosen, dict) or set(chosen) != tiers:
            return f"complexity_thinking_levels for {slug} must set easy, medium and hard"
        for level in chosen.values():
            error = thinking_level_error(slug, level)
            if error:
                return error
    return None
