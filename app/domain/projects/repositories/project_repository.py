import os

from app.models.Project import Project


class ProjectRepository:
    async def find_or_fail(self, project_id: int) -> Project:
        return await Project.find_or_fail(project_id)

    async def find_by_path(self, path: str) -> Project | None:
        expanded = os.path.expanduser(path).rstrip("/")
        for project in await Project.all():
            if os.path.expanduser(project.path).rstrip("/") == expanded:
                return project
        return None
