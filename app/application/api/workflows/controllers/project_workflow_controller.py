from fastapi.responses import JSONResponse, Response

from app.application.api.workflows.requests.project_workflow_request import (
    ProjectWorkflowUpdateRequest,
)
from app.application.api.workflows.resources.project_workflow_resource import (
    serialize_resolved_workflow,
)
from app.domain.workflows.actions.project_workflow_delete_action import ProjectWorkflowDeleteAction
from app.domain.workflows.actions.project_workflow_update_action import ProjectWorkflowUpdateAction
from app.domain.workflows.services.workflow_resolver import WorkflowResolver
from app.models.Project import Project


async def show(project_id: int) -> JSONResponse:
    await Project.find_or_fail(project_id)
    resolved = await WorkflowResolver().resolve_for_project(project_id)
    return JSONResponse({"data": serialize_resolved_workflow(resolved)})


async def update(body: ProjectWorkflowUpdateRequest, project_id: int) -> JSONResponse:
    custom_steps = (
        [step.model_dump() for step in body.custom_steps] if body.custom_steps is not None else None
    )
    resolved = await ProjectWorkflowUpdateAction.prepare(
        project_id=project_id,
        mode=body.mode,
        workflow_id=body.workflow_id,
        custom_steps=custom_steps,
    ).handle()
    return JSONResponse({"data": serialize_resolved_workflow(resolved)})


async def destroy(project_id: int) -> Response:
    await ProjectWorkflowDeleteAction.prepare(project_id).handle()
    return Response(status_code=204)
