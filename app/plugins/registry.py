from typing import TYPE_CHECKING, Optional

from app.domain.plugins.services.plugin_resolution import effective_enabled

if TYPE_CHECKING:
    from fastapi import FastAPI
    from fastapi_startkit.mcp import Tool

    from app.plugins.base import Plugin


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, "Plugin"] = {}
        self._active: set[str] = set()
        self._fastapi: Optional["FastAPI"] = None
        self._routes: dict[str, list] = {}

    def bind_app(self, fastapi: "FastAPI") -> None:
        self._fastapi = fastapi

    def register(self, plugin: "Plugin") -> None:
        self._plugins[plugin.slug] = plugin

    def unregister(self, slug: str) -> None:
        self.deactivate(slug)
        self._plugins.pop(slug, None)

    def all(self) -> "list[Plugin]":
        return list(self._plugins.values())

    def get(self, slug: str) -> "Optional[Plugin]":
        return self._plugins.get(slug)

    def is_active(self, slug: str) -> bool:
        return slug in self._active

    def activate(self, slug: str) -> None:
        plugin = self._plugins.get(slug)
        if plugin is None or slug in self._active:
            return
        if self._fastapi is not None:
            routes = self._fastapi.router.routes
            before = set(id(r) for r in routes)
            for router in plugin.routers():
                self._fastapi.include_router(router)
            added = [r for r in routes if id(r) not in before]
            for route in added:
                routes.remove(route)
            for route in reversed(added):
                routes.insert(0, route)
            self._routes[slug] = added
            self._fastapi.openapi_schema = None
        self._active.add(slug)

    def deactivate(self, slug: str) -> None:
        if slug not in self._active:
            return
        if self._fastapi is not None:
            for route in self._routes.pop(slug, []):
                try:
                    self._fastapi.router.routes.remove(route)
                except ValueError:
                    pass
            self._fastapi.openapi_schema = None
        self._active.discard(slug)

    def active_tool_classes(self) -> "list[type[Tool]]":
        return self.active_tool_classes_for_overrides(None)

    def active_tool_classes_for_overrides(
        self, overrides: dict[str, bool] | None
    ) -> "list[type[Tool]]":
        tools: list = []
        for slug, plugin in self._plugins.items():
            project_override = overrides.get(slug) if overrides is not None else None
            if effective_enabled(slug in self._active, project_override):
                tools.extend(plugin.tools())
        return tools
