from app.domain.workflows.actions.workflow_store_action import (
    normalize_steps_payload,
    slugify_workflow_name,
)
from app.domain.workflows.exceptions import WorkflowConflictError, WorkflowValidationError
from app.domain.workflows.models.workflow import Workflow
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository


class WorkflowUpdateAction:
    def __init__(self, workflow_id: int, fields: dict) -> None:
        self.workflow_id = workflow_id
        self.fields = fields
        self.workflows = WorkflowRepository()

    @staticmethod
    def prepare(workflow_id: int, fields: dict) -> "WorkflowUpdateAction":
        return WorkflowUpdateAction(workflow_id=workflow_id, fields=fields)

    async def handle(self) -> Workflow:
        workflow = await self.workflows.find_or_fail(self.workflow_id)
        updates: dict = {}

        if "name" in self.fields and self.fields["name"] is not None:
            cleaned_name = str(self.fields["name"]).strip()
            if not cleaned_name:
                raise WorkflowValidationError("Workflow name is required.")
            updates["name"] = cleaned_name

        if "slug" in self.fields and self.fields["slug"] is not None:
            raw_slug = str(self.fields["slug"]).strip()
            if not raw_slug:
                raise WorkflowValidationError("Workflow slug cannot be empty.")
            candidate_slug = slugify_workflow_name(raw_slug)
            if bool(workflow.is_builtin) and candidate_slug != str(workflow.slug):
                raise WorkflowConflictError("Built-in workflow slugs cannot be changed.")
            existing = await self.workflows.find_by_slug(candidate_slug)
            if existing is not None and int(existing.id) != int(workflow.id):
                raise WorkflowConflictError(f"Workflow slug '{candidate_slug}' already exists.")
            updates["slug"] = candidate_slug

        if "description" in self.fields and self.fields["description"] is not None:
            updates["description"] = str(self.fields["description"]).strip()

        if "steps" in self.fields and self.fields["steps"] is not None:
            updates["steps"] = normalize_steps_payload(self.fields["steps"])

        if "is_default" in self.fields and self.fields["is_default"] is not None:
            next_default = bool(self.fields["is_default"])
            if next_default:
                await Workflow.where("is_default", True).update({"is_default": False})
                updates["is_default"] = True
            elif bool(workflow.is_default):
                raise WorkflowValidationError(
                    "Set another workflow as default before unsetting the current default."
                )

        if updates:
            await workflow.update(updates)
        return await self.workflows.find_or_fail(self.workflow_id)
