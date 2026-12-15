from app.domain.workflows.models.project_workflow import ProjectWorkflow


class ProjectWorkflowRepository:
    async def find_for_project(self, project_id: int) -> ProjectWorkflow | None:
        return await ProjectWorkflow.where("project_id", project_id).first()

    async def all_overrides(self) -> list[ProjectWorkflow]:
        rows = await ProjectWorkflow.order_by("id", "asc").get()
        return list(rows)
