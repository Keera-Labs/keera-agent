from fastapi import Response
from fastapi.responses import JSONResponse
from fastapi_startkit.application import app

from app.application.api.plugins.requests.project_plugin_request import (
    ProjectPluginUpdateRequest,
)
from app.domain.plugins.actions.project_plugin_reset_action import ProjectPluginResetAction
from app.domain.plugins.actions.project_plugin_update_action import ProjectPluginUpdateAction
from app.domain.plugins.models.project_plugin import ProjectPlugin
from app.domain.plugins.repositories.project_plugin_repository import ProjectPluginRepository
from app.domain.plugins.services.plugin_resolution import effective_enabled
from app.models.Project import Project
from app.plugins.base import Plugin
from app.plugins.registry import PluginRegistry


def _registry() -> PluginRegistry:
    return app().make("plugins")


def _present(plugin: Plugin, global_active: bool, override: ProjectPlugin | None) -> dict:
    override_enabled = override.enabled if override is not None else None
    config = dict(override.config or {}) if override is not None else {}
    return {
        "slug": plugin.slug,
        "name": plugin.name,
        "description": plugin.description,
        "version": getattr(plugin, "version", None),
        "path": plugin.path,
        "source": getattr(plugin, "source", "builtin"),
        "config_schema": plugin.config_schema(),
        "global_active": global_active,
        "enabled": override_enabled,
        "effective_enabled": effective_enabled(global_active, override_enabled),
        "config": config,
    }


async def index(project_id: int) -> JSONResponse:
    await Project.find_or_fail(project_id)
    registry = _registry()
    overrides = {
        row.plugin_slug: row for row in await ProjectPluginRepository().for_project(project_id)
    }
    data = [
        _present(plugin, registry.is_active(plugin.slug), overrides.get(plugin.slug))
        for plugin in registry.all()
    ]
    return JSONResponse({"data": data})


async def update(project_id: int, slug: str, body: ProjectPluginUpdateRequest) -> JSONResponse:
    registry = _registry()
    override = await ProjectPluginUpdateAction.prepare(
        registry=registry,
        project_id=project_id,
        plugin_slug=slug,
        enabled=body.enabled,
        update_enabled="enabled" in body.model_fields_set,
        config=body.config,
        update_config="config" in body.model_fields_set,
    ).handle()
    plugin = registry.get(slug)
    return JSONResponse({"data": _present(plugin, registry.is_active(slug), override)})


async def destroy(project_id: int, slug: str) -> Response:
    await ProjectPluginResetAction.prepare(
        registry=_registry(),
        project_id=project_id,
        plugin_slug=slug,
    ).handle()
    return Response(status_code=204)
