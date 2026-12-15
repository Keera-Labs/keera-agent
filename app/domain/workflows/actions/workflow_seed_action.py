from app.domain.workflows.constants.builtin_workflows import BUILTIN_WORKFLOWS
from app.domain.workflows.models.workflow import Workflow
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository


class WorkflowSeedAction:
    def __init__(self) -> None:
        self.workflows = WorkflowRepository()

    @staticmethod
    def prepare() -> "WorkflowSeedAction":
        return WorkflowSeedAction()

    async def handle(self) -> list[Workflow]:
        created: list[Workflow] = []
        existing_default = await Workflow.where("is_default", True).first()
        for seed in BUILTIN_WORKFLOWS:
            existing = await self.workflows.find_by_slug(seed["slug"])
            if existing is not None:
                continue
            payload = dict(seed)
            if existing_default is not None:
                payload["is_default"] = False
            workflow = await Workflow.create(payload)
            if payload["is_default"]:
                existing_default = workflow
            created.append(workflow)
        return created
