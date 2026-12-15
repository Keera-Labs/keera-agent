from fastapi_startkit.masoniteorm import Model


class ProjectMcpOverride(Model):
    __table__ = "project_mcp_overrides"
    __timestamps__ = True

    id: int
    project_id: int
    mcp_server_id: int
    enabled: bool
    created_at: str | None
    updated_at: str | None
