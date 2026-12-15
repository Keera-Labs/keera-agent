from fastapi_startkit.masoniteorm import Model

from app.models.casts import NullableInt


class McpServer(Model):
    __table__ = "mcp_servers"
    __timestamps__ = True

    id: int
    project_id: NullableInt
    name: str
    transport: str
    command: str | None
    args: list
    url: str | None
    env: dict
    enabled: bool
    providers: list
    source: str
    created_at: str | None
    updated_at: str | None
