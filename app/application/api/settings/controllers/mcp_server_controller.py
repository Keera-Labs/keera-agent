from fastapi.responses import Response
from fastapi_startkit.jsonapi import ResourceCollection

from app.application.api.settings.requests.mcp_server_request import (
    McpServerStoreRequest,
    McpServerUpdateRequest,
)
from app.application.api.settings.resources.mcp_server_resource import McpServerResource
from app.domain.settings.actions.mcp_config_sync_action import McpConfigSyncAction
from app.domain.settings.actions.mcp_server_delete_action import McpServerDeleteAction
from app.domain.settings.actions.mcp_server_store_action import McpServerStoreAction
from app.domain.settings.actions.mcp_server_update_action import McpServerUpdateAction
from app.domain.settings.repositories.mcp_server_repository import McpServerRepository
from app.infrastructure.services.mcp.provider_config_writer import ProviderMcpConfigWriter


async def index() -> ResourceCollection:
    servers = await McpServerRepository().all_global()
    return McpServerResource.collection(servers)


async def store(body: McpServerStoreRequest) -> McpServerResource:
    server = await McpServerStoreAction.prepare(body.model_dump()).handle()
    await McpConfigSyncAction.prepare(writer=ProviderMcpConfigWriter()).handle()
    return McpServerResource(server)


async def update(server_id: int, body: McpServerUpdateRequest) -> McpServerResource:
    server, renamed_from = await McpServerUpdateAction.prepare(
        server_id, body.model_dump(exclude_unset=True)
    ).handle()
    removed = {renamed_from} if renamed_from else set()
    await McpConfigSyncAction.prepare(
        writer=ProviderMcpConfigWriter(), removed_names=removed
    ).handle()
    return McpServerResource(server)


async def destroy(server_id: int) -> Response:
    removed_name = await McpServerDeleteAction.prepare(server_id).handle()
    await McpConfigSyncAction.prepare(
        writer=ProviderMcpConfigWriter(), removed_names={removed_name}
    ).handle()
    return Response(status_code=204)
