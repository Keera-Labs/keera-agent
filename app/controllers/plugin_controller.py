import logging

from fastapi.responses import JSONResponse
from fastapi_startkit.application import app

from app.application.api.plugins.requests.plugin_request import PluginStoreRequest
from app.domain.plugins.actions.plugin_register_action import PluginRegisterAction
from app.domain.plugins.models.project_plugin import ProjectPlugin
from app.models.Plugin import Plugin as PluginModel
from app.plugins.registry import PluginRegistry

logger = logging.getLogger("keera.plugins")


def _registry() -> PluginRegistry:
    return app().make("plugins")


def _present(plugin, active: bool, config: dict | None = None) -> dict:
    return {
        "slug": plugin.slug,
        "name": plugin.name,
        "description": plugin.description,
        "version": getattr(plugin, "version", None),
        "path": plugin.path,
        "source": getattr(plugin, "source", "builtin"),
        "config": dict(config or {}),
        "config_schema": plugin.config_schema(),
        "active": active,
    }


async def index():
    registry = _registry()
    rows = {row.slug: row for row in await PluginModel.all()}
    data = [
        _present(
            p,
            registry.is_active(p.slug),
            rows[p.slug].config if p.slug in rows else {},
        )
        for p in registry.all()
    ]
    return JSONResponse({"data": data})


async def store(body: PluginStoreRequest):
    plugin = await PluginRegisterAction.prepare(_registry(), body.path).handle()
    return JSONResponse({"data": _present(plugin, False, {})})


async def activate(slug: str):
    return await _set_active(slug, True)


async def deactivate(slug: str):
    return await _set_active(slug, False)


async def uninstall(slug: str):
    registry = _registry()
    plugin = registry.get(slug)
    if plugin is None:
        return JSONResponse({"error": f"plugin '{slug}' not found"}, status_code=404)

    was_active = registry.is_active(slug)
    try:
        if was_active:
            await plugin.deactivate()
        await plugin.uninstall()
    except Exception:
        logger.exception("Plugin '%s' uninstall failed", slug)
        return JSONResponse({"error": f"plugin '{slug}' uninstall failed"}, status_code=500)

    if was_active:
        registry.deactivate(slug)
    await ProjectPlugin.where("plugin_slug", slug).delete()
    await PluginModel.where("slug", slug).delete()
    if getattr(plugin, "source", "builtin") == "custom":
        registry.unregister(slug)

    return JSONResponse({"data": _present(plugin, False, {})})


async def _set_active(slug: str, active: bool):
    registry = _registry()
    plugin = registry.get(slug)
    if plugin is None:
        return JSONResponse({"error": f"plugin '{slug}' not found"}, status_code=404)

    row = await PluginModel.where("slug", slug).first()
    currently_active = bool(row.active) if row is not None else False
    config = dict(row.config or {}) if row is not None else {}

    if currently_active == active:
        return JSONResponse({"data": _present(plugin, active, config)})

    try:
        if active:
            await plugin.activate()
        else:
            await plugin.deactivate()
    except Exception:
        action = "activation" if active else "deactivation"
        logger.exception("Plugin '%s' %s hook failed", slug, action)
        return JSONResponse({"error": f"plugin '{slug}' {action} failed"}, status_code=500)

    if active:
        registry.activate(slug)
    else:
        registry.deactivate(slug)

    if row is None:
        await PluginModel.create(
            {
                "slug": plugin.slug,
                "name": plugin.name,
                "description": plugin.description,
                "path": plugin.path,
                "source": getattr(plugin, "source", "builtin"),
                "config": {},
                "active": active,
            }
        )
    else:
        await row.update({"active": active})

    return JSONResponse({"data": _present(plugin, active, config)})
