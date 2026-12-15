from fastapi.responses import JSONResponse, Response

from app.application.api.settings.requests.mcp_server_request import (
    McpServerStoreRequest,
    ProjectMcpServerUpdateRequest,
)
from app.application.api.settings.resources.mcp_server_resource import (
    serialize_effective_mcp_server,
)
from app.domain.settings.actions.mcp_config_sync_action import McpConfigSyncAction
from app.domain.settings.actions.mcp_server_store_action import McpServerStoreAction
from app.domain.settings.actions.project_mcp_override_update_action import (
    ProjectMcpOverrideUpdateAction,
)
from app.domain.settings.actions.project_mcp_server_delete_action import (
    ProjectMcpServerDeleteAction,
)
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.domain.settings.services.mcp_resolution import EffectiveMcpServer, as_bool
from app.infrastructure.services.mcp.provider_config_writer import ProviderMcpConfigWriter
from app.models.Project import Project


async def index(project_id: int) -> JSONResponse:
    await Project.find_or_fail(project_id)
    effective = await McpServerRepository().effective_for_project(project_id)
    return JSONResponse({"data": [serialize_effective_mcp_server(item) for item in effective]})


async def store(project_id: int, body: McpServerStoreRequest) -> JSONResponse:
    server = await McpServerStoreAction.prepare(body.model_dump(), project_id=project_id).handle()
    await McpConfigSyncAction.prepare(
        writer=ProviderMcpConfigWriter(), project_id=project_id
    ).handle()
    effective = EffectiveMcpServer(
        server=server,
        scope="project",
        effective_enabled=as_bool(server.enabled),
        has_override=False,
        override_enabled=None,
    )
    return JSONResponse({"data": serialize_effective_mcp_server(effective)})


async def update(
    project_id: int, server_id: int, body: ProjectMcpServerUpdateRequest
) -> JSONResponse:
    effective, renamed_from = await ProjectMcpOverrideUpdateAction.prepare(
        project_id, server_id, body.model_dump(exclude_unset=True)
    ).handle()
    removed = {renamed_from} if renamed_from else set()
    await McpConfigSyncAction.prepare(
        writer=ProviderMcpConfigWriter(), project_id=project_id, removed_names=removed
    ).handle()
    return JSONResponse({"data": serialize_effective_mcp_server(effective)})


async def destroy(project_id: int, server_id: int) -> Response:
    removed_name = await ProjectMcpServerDeleteAction.prepare(project_id, server_id).handle()
    removed = {removed_name} if removed_name else set()
    await McpConfigSyncAction.prepare(
        writer=ProviderMcpConfigWriter(), project_id=project_id, removed_names=removed
    ).handle()
    return Response(status_code=204)
