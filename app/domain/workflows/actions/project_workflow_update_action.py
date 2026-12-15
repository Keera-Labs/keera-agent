from app.domain.workflows.actions.workflow_store_action import normalize_steps_payload
from app.domain.workflows.exceptions import WorkflowValidationError
from app.domain.workflows.models.project_workflow import ProjectWorkflow
from app.domain.workflows.repositories.project_workflow_repository import ProjectWorkflowRepository
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository
from app.domain.workflows.services.workflow_resolver import ResolvedWorkflow, WorkflowResolver
from app.models.Project import Project


class ProjectWorkflowUpdateAction:
    def __init__(
        self,
        project_id: int,
        mode: str,
        workflow_id: int | None = None,
        custom_steps: list[dict] | None = None,
    ) -> None:
        self.project_id = project_id
        self.mode = mode
        self.workflow_id = workflow_id
        self.custom_steps = custom_steps
        self.workflows = WorkflowRepository()
        self.project_workflows = ProjectWorkflowRepository()
        self.resolver = WorkflowResolver()

    @staticmethod
    def prepare(
        project_id: int,
        mode: str,
        workflow_id: int | None = None,
        custom_steps: list[dict] | None = None,
    ) -> "ProjectWorkflowUpdateAction":
        return ProjectWorkflowUpdateAction(
            project_id=project_id,
            mode=mode,
            workflow_id=workflow_id,
            custom_steps=custom_steps,
        )

    async def handle(self) -> ResolvedWorkflow:
        await Project.find_or_fail(self.project_id)

        selected_workflow_id = self.workflow_id
        if selected_workflow_id is not None:
            await self.workflows.find_or_fail(selected_workflow_id)
        else:
            default_workflow = await self.workflows.find_default()
            selected_workflow_id = int(default_workflow.id) if default_workflow else None

        if self.mode == "custom":
            if self.custom_steps is None:
                raise WorkflowValidationError("Custom workflow requires steps.")
            cleaned_steps: list[dict] | None = normalize_steps_payload(self.custom_steps)
        else:
            cleaned_steps = None

        payload = {
            "project_id": self.project_id,
            "mode": self.mode,
            "workflow_id": selected_workflow_id,
            "custom_steps": cleaned_steps,
        }
        existing = await self.project_workflows.find_for_project(self.project_id)
        if existing is not None:
            await existing.update(payload)
        else:
            await ProjectWorkflow.create(payload)

        return await self.resolver.resolve_for_project(self.project_id)
