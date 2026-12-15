import re

from app.domain.workflows.exceptions import WorkflowConflictError, WorkflowValidationError
from app.domain.workflows.models.workflow import Workflow
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository


def slugify_workflow_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "workflow"


def normalize_steps_payload(steps: list[dict]) -> list[dict]:
    if not steps:
        raise WorkflowValidationError("Workflow must contain at least one step.")
    normalized: list[dict] = []
    for index, step in enumerate(steps):
        name = str(step.get("name", "")).strip()
        role = str(step.get("role", "")).strip()
        pass_condition = str(step.get("pass_condition", "")).strip()
        if not name:
            raise WorkflowValidationError(f"Step {index + 1} must have a name.")
        if not role:
            raise WorkflowValidationError(f"Step {index + 1} must have a role.")
        if not pass_condition:
            raise WorkflowValidationError(f"Step {index + 1} must have a pass condition.")
        step_id = str(step.get("id", "")).strip() or f"{slugify_workflow_name(name)}-{index + 1}"
        raw_fail = step.get("fail_action")
        fail_action = str(raw_fail).strip() if raw_fail is not None else None
        normalized.append(
            {
                "id": step_id,
                "name": name,
                "role": role,
                "pass_condition": pass_condition,
                "fail_action": fail_action or None,
            }
        )
    return normalized


class WorkflowStoreAction:
    def __init__(
        self,
        name: str,
        steps: list[dict],
        slug: str | None = None,
        description: str = "",
        is_default: bool = False,
    ) -> None:
        self.name = name
        self.steps = steps
        self.slug = slug
        self.description = description
        self.is_default = is_default
        self.workflows = WorkflowRepository()

    @staticmethod
    def prepare(
        name: str,
        steps: list[dict],
        slug: str | None = None,
        description: str = "",
        is_default: bool = False,
    ) -> "WorkflowStoreAction":
        return WorkflowStoreAction(
            name=name,
            steps=steps,
            slug=slug,
            description=description,
            is_default=is_default,
        )

    async def handle(self) -> Workflow:
        cleaned_name = self.name.strip()
        if not cleaned_name:
            raise WorkflowValidationError("Workflow name is required.")

        cleaned_steps = normalize_steps_payload(self.steps)
        candidate_slug = (
            slugify_workflow_name(self.slug)
            if self.slug and self.slug.strip()
            else await self._unique_slug_for(cleaned_name)
        )
        if await self.workflows.find_by_slug(candidate_slug) is not None:
            raise WorkflowConflictError(f"Workflow slug '{candidate_slug}' already exists.")

        if self.is_default:
            await Workflow.where("is_default", True).update({"is_default": False})

        return await Workflow.create(
            {
                "slug": candidate_slug,
                "name": cleaned_name,
                "description": self.description.strip(),
                "steps": cleaned_steps,
                "is_builtin": False,
                "is_default": bool(self.is_default),
            }
        )

    async def _unique_slug_for(self, name: str) -> str:
        base = slugify_workflow_name(name)
        if await self.workflows.find_by_slug(base) is None:
            return base
        suffix = 2
        while await self.workflows.find_by_slug(f"{base}-{suffix}") is not None:
            suffix += 1
        return f"{base}-{suffix}"
