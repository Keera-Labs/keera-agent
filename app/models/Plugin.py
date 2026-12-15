from fastapi_startkit.masoniteorm import Model

from app.models.casts import JsonDict


class Plugin(Model):
    __table__ = "plugins"
    __timestamps__ = False

    id: int
    slug: str
    name: str
    description: str | None
    path: str | None
    source: str | None
    config: JsonDict
    active: bool
    created_at: str | None
    updated_at: str | None
