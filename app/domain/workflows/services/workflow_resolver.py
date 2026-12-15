from dataclasses import dataclass

from app.domain.workflows.models.project_workflow import ProjectWorkflow
from app.domain.workflows.models.workflow import Workflow
from app.domain.workflows.repositories.project_workflow_repository import ProjectWorkflowRepository
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository


@dataclass(frozen=True)
class ResolvedWorkflow:
    project_id: int
    mode: str
    source: str
    is_override: bool
    workflow: Workflow | None
    steps: list[dict]


def resolve_effective_workflow(
    project_id: int,
    override: ProjectWorkflow | None,
    global_workflows: list[Workflow],
) -> ResolvedWorkflow:
    by_id = {int(workflow.id): workflow for workflow in global_workflows}
    default_workflow = next(
        (workflow for workflow in global_workflows if bool(workflow.is_default)),
        global_workflows[0] if global_workflows else None,
    )

    if override is None:
        return ResolvedWorkflow(
            project_id=project_id,
            mode="global",
            source="global",
            is_override=False,
            workflow=default_workflow,
            steps=default_workflow.normalized_steps() if default_workflow else [],
        )

    base_workflow = (
        by_id.get(int(override.workflow_id))
        if override.workflow_id is not None
        else default_workflow
    ) or default_workflow

    if override.mode == "custom" and override.normalized_custom_steps() is not None:
        return ResolvedWorkflow(
            project_id=project_id,
            mode="custom",
            source="custom",
            is_override=True,
            workflow=base_workflow,
            steps=override.normalized_custom_steps() or [],
        )

    is_override = (
        base_workflow is not None
        and default_workflow is not None
        and int(base_workflow.id) != int(default_workflow.id)
    )
    return ResolvedWorkflow(
        project_id=project_id,
        mode="global",
        source="global",
        is_override=is_override,
        workflow=base_workflow,
        steps=base_workflow.normalized_steps() if base_workflow else [],
    )


class WorkflowResolver:
    def __init__(self) -> None:
        self.workflows = WorkflowRepository()
        self.project_workflows = ProjectWorkflowRepository()

    async def resolve_for_project(self, project_id: int) -> ResolvedWorkflow:
        global_workflows = await self.workflows.all()
        override = await self.project_workflows.find_for_project(project_id)
        return resolve_effective_workflow(project_id, override, global_workflows)
