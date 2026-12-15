from fastapi_startkit.masoniteorm import Model

from app.models.casts import JsonDict, NullableBool


class ProjectPlugin(Model):
    __table__ = "project_plugins"
    __timestamps__ = False

    id: int
    project_id: int
    plugin_slug: str
    enabled: NullableBool
    config: JsonDict
    created_at: str | None
    updated_at: str | None
