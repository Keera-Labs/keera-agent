from app.domain.workflows.exceptions import WorkflowConflictError
from app.domain.workflows.models.project_workflow import ProjectWorkflow
from app.domain.workflows.models.workflow import Workflow
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository


class WorkflowDeleteAction:
    def __init__(self, workflow_id: int) -> None:
        self.workflow_id = workflow_id
        self.workflows = WorkflowRepository()

    @staticmethod
    def prepare(workflow_id: int) -> "WorkflowDeleteAction":
        return WorkflowDeleteAction(workflow_id=workflow_id)

    async def handle(self) -> None:
        workflow = await self.workflows.find_or_fail(self.workflow_id)
        if bool(workflow.is_builtin):
            raise WorkflowConflictError("Built-in workflows cannot be deleted.")

        was_default = bool(workflow.is_default)
        await ProjectWorkflow.where("workflow_id", workflow.id).update({"workflow_id": None})
        await workflow.delete()

        if was_default:
            fallback = await Workflow.order_by("is_builtin", "desc").order_by("id", "asc").first()
            if fallback is not None:
                await fallback.update({"is_default": True})
