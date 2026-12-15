from app.domain.workflows.repositories.project_workflow_repository import ProjectWorkflowRepository
from app.models.Project import Project


class ProjectWorkflowDeleteAction:
    def __init__(self, project_id: int) -> None:
        self.project_id = project_id
        self.project_workflows = ProjectWorkflowRepository()

    @staticmethod
    def prepare(project_id: int) -> "ProjectWorkflowDeleteAction":
        return ProjectWorkflowDeleteAction(project_id=project_id)

    async def handle(self) -> None:
        await Project.find_or_fail(self.project_id)
        existing = await self.project_workflows.find_for_project(self.project_id)
        if existing is not None:
            await existing.delete()
