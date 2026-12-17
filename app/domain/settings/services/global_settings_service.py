import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.ai import providers
from app.constant.complexity import TaskComplexity
from app.models.GlobalSettings import GlobalSettings

SettingsModel = TypeVar("SettingsModel", bound=BaseModel)

DEFAULT_SETTINGS: dict = {
    "max_agents_per_project": 10,
    "provider_models": {
        provider.slug: list(provider.default_models) for provider in providers.all()
    },
    "default_provider": "codex",
    "enforce_default_provider": False,
    "provider_distribution": "default",
    "distribution_providers": [provider.slug for provider in providers.all()],
    "provider_enabled": {provider.slug: True for provider in providers.all()},
    "provider_config_dirs": {
        provider.slug: provider.default_config_dir for provider in providers.all()
    },
    "claude_separate_config_per_agent": False,
}

PROVIDER_DISTRIBUTION_MODES = ("default", "even", "auto")


def _load_json(value):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def _resolve_complexity_models(
    saved: dict, provider_models: dict[str, list[str]]
) -> dict[str, dict[str, str]]:
    resolved: dict[str, dict[str, str]] = {}
    for provider in providers.all():
        configured = provider_models.get(provider.slug, [])
        chosen = saved.get(provider.slug) if isinstance(saved.get(provider.slug), dict) else {}
        tiers: dict[str, str] = {}
        for complexity in TaskComplexity:
            default = complexity.model(provider.slug)
            for candidate in (chosen.get(complexity.value), default, *configured[:1]):
                if candidate in configured:
                    tiers[complexity.value] = candidate
                    break
            else:
                tiers[complexity.value] = default
        resolved[provider.slug] = tiers
    return resolved


def _resolve_complexity_thinking_levels(saved: dict) -> dict[str, dict[str, str | None]]:
    resolved: dict[str, dict[str, str | None]] = {}
    for provider in providers.all():
        chosen = saved.get(provider.slug) if isinstance(saved.get(provider.slug), dict) else {}
        resolved[provider.slug] = {
            complexity.value: (
                chosen.get(complexity.value)
                if chosen.get(complexity.value) in provider.thinking_levels
                else None
            )
            for complexity in TaskComplexity
        }
    return resolved


def _provider_payload(
    model_settings: dict[str, list[str]],
    enabled_settings: dict[str, bool],
    config_dirs: dict[str, str],
) -> list[dict]:
    return [
        {
            "slug": provider.slug,
            "name": provider.display_name,
            "models": model_settings.get(provider.slug, list(provider.default_models)),
            "thinking_levels": list(provider.thinking_levels),
            "enabled": enabled_settings.get(provider.slug, True),
            "config_dir": config_dirs.get(provider.slug, provider.default_config_dir),
            "default_config_dir": provider.default_config_dir,
        }
        for provider in providers.all()
    ]


async def read_global_settings() -> dict:
    rows = await GlobalSettings.all()
    known_slugs = {provider.slug for provider in providers.all()}
    result = {
        "max_agents_per_project": DEFAULT_SETTINGS["max_agents_per_project"],
        "provider_models": dict(DEFAULT_SETTINGS["provider_models"]),
        "default_provider": DEFAULT_SETTINGS["default_provider"],
        "enforce_default_provider": DEFAULT_SETTINGS["enforce_default_provider"],
        "provider_distribution": DEFAULT_SETTINGS["provider_distribution"],
        "distribution_providers": list(DEFAULT_SETTINGS["distribution_providers"]),
        "provider_enabled": dict(DEFAULT_SETTINGS["provider_enabled"]),
        "provider_config_dirs": dict(DEFAULT_SETTINGS["provider_config_dirs"]),
        "claude_separate_config_per_agent": DEFAULT_SETTINGS["claude_separate_config_per_agent"],
    }
    saved_complexity_models: dict = {}
    saved_thinking_levels: dict = {}
    for row in rows:
        key = row.key
        if key == "max_agents_per_project":
            try:
                result[key] = int(row.value)
            except (TypeError, ValueError):
                pass
        elif key == "provider_models":
            try:
                stored = json.loads(row.value)
                if isinstance(stored, dict):
                    result[key] = {
                        **result[key],
                        **{
                            slug: models
                            for slug, models in stored.items()
                            if isinstance(slug, str)
                            and isinstance(models, list)
                            and all(isinstance(model, str) for model in models)
                        },
                    }
            except (TypeError, ValueError, json.JSONDecodeError):
                pass
        elif key == "default_provider":
            if row.value in known_slugs:
                result[key] = row.value
        elif key == "enforce_default_provider":
            result[key] = row.value.lower() == "true"
        elif key == "provider_distribution":
            if row.value in PROVIDER_DISTRIBUTION_MODES:
                result[key] = row.value
        elif key == "distribution_providers":
            stored = _load_json(row.value)
            if isinstance(stored, list):
                result[key] = [
                    provider.slug for provider in providers.all() if provider.slug in stored
                ]
        elif key == "provider_enabled":
            stored = _load_json(row.value)
            if isinstance(stored, dict):
                result[key] = {
                    **result[key],
                    **{
                        slug: value
                        for slug, value in stored.items()
                        if slug in known_slugs and isinstance(value, bool)
                    },
                }
        elif key == "provider_config_dirs":
            stored = _load_json(row.value)
            if isinstance(stored, dict):
                result[key] = {
                    **result[key],
                    **{
                        slug: value.strip() or DEFAULT_SETTINGS["provider_config_dirs"][slug]
                        for slug, value in stored.items()
                        if slug in known_slugs and isinstance(value, str)
                    },
                }
        elif key == "claude_separate_config_per_agent":
            result[key] = row.value.lower() == "true"
        elif key == "complexity_models":
            stored = _load_json(row.value)
            if isinstance(stored, dict):
                saved_complexity_models = stored
        elif key == "complexity_thinking_levels":
            stored = _load_json(row.value)
            if isinstance(stored, dict):
                saved_thinking_levels = stored
    result["provider_enabled"][result["default_provider"]] = True
    result["providers"] = _provider_payload(
        result["provider_models"],
        result["provider_enabled"],
        result["provider_config_dirs"],
    )
    result["complexity_models"] = _resolve_complexity_models(
        saved_complexity_models, result["provider_models"]
    )
    result["complexity_thinking_levels"] = _resolve_complexity_thinking_levels(
        saved_thinking_levels
    )
    return result


async def read_typed_global_setting(
    key: str, model: type[SettingsModel]
) -> SettingsModel | None:
    row = await GlobalSettings.where("key", key).first()
    if not row:
        return None
    try:
        return model.model_validate(json.loads(row.value))
    except (TypeError, ValueError, ValidationError):
        return None


async def write_global_setting(key: str, value) -> None:
    existing = await GlobalSettings.where("key", key).first()
    if existing:
        existing.value = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
        await existing.save()
    else:
        stored = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
        await GlobalSettings.create({"key": key, "value": stored})


async def provider_model_is_configured(provider: str, model: str) -> bool:
    try:
        providers.get(provider)
    except ValueError:
        return False
    settings = await read_global_settings()
    return model in settings["provider_models"].get(provider, [])


async def complexity_model(provider: str, complexity: TaskComplexity) -> str:
    settings = await read_global_settings()
    return settings["complexity_models"][provider][TaskComplexity(complexity).value]


async def complexity_thinking_level(provider: str, complexity: TaskComplexity) -> str | None:
    settings = await read_global_settings()
    return settings["complexity_thinking_levels"][provider][TaskComplexity(complexity).value]


def thinking_level_error(provider: str, level: str | None) -> str | None:
    if level is None:
        return None
    supported = providers.get(provider).thinking_levels
    if level not in supported:
        return (
            f"Thinking level '{level}' is not supported by {provider}; "
            f"allowed: {', '.join(supported)}"
        )
    return None
