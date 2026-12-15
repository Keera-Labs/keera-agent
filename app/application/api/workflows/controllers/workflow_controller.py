from fastapi.responses import Response
from fastapi_startkit.jsonapi import ResourceCollection

from app.application.api.workflows.requests.workflow_request import (
    WorkflowStoreRequest,
    WorkflowUpdateRequest,
)
from app.application.api.workflows.resources.workflow_resource import WorkflowResource
from app.domain.workflows.actions.workflow_delete_action import WorkflowDeleteAction
from app.domain.workflows.actions.workflow_store_action import WorkflowStoreAction
from app.domain.workflows.actions.workflow_update_action import WorkflowUpdateAction
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository


async def index() -> ResourceCollection:
    workflows = await WorkflowRepository().all()
    return WorkflowResource.collection(workflows)


async def store(body: WorkflowStoreRequest) -> WorkflowResource:
    workflow = await WorkflowStoreAction.prepare(
        name=body.name,
        slug=body.slug,
        description=body.description,
        steps=[step.model_dump() for step in body.steps],
        is_default=body.is_default,
    ).handle()
    return WorkflowResource(workflow)


async def update(body: WorkflowUpdateRequest, workflow_id: int) -> WorkflowResource:
    fields = body.model_dump(exclude_unset=True)
    if "steps" in fields and body.steps is not None:
        fields["steps"] = [step.model_dump() for step in body.steps]
    workflow = await WorkflowUpdateAction.prepare(workflow_id, fields).handle()
    return WorkflowResource(workflow)


async def destroy(workflow_id: int) -> Response:
    await WorkflowDeleteAction.prepare(workflow_id).handle()
    return Response(status_code=204)
