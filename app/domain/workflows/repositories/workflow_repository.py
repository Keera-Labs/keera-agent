from app.domain.workflows.models.workflow import Workflow


class WorkflowRepository:
    async def all(self) -> list[Workflow]:
        rows = await Workflow.order_by("is_builtin", "desc").order_by("id", "asc").get()
        return list(rows)

    async def find(self, workflow_id: int) -> Workflow | None:
        return await Workflow.find(workflow_id)

    async def find_or_fail(self, workflow_id: int) -> Workflow:
        return await Workflow.find_or_fail(workflow_id)

    async def find_by_slug(self, slug: str) -> Workflow | None:
        return await Workflow.where("slug", slug).first()

    async def find_default(self) -> Workflow | None:
        default = await Workflow.where("is_default", True).order_by("id", "asc").first()
        if default is not None:
            return default
        return await Workflow.order_by("is_builtin", "desc").order_by("id", "asc").first()
