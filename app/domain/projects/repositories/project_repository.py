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

    async def find_by_cwd(self, cwd: str) -> Project | None:
        project = await Project.where("path", cwd).first()
        if project:
            return project
        all_projects = await Project.all()
        match = next((p for p in all_projects if os.path.expanduser(p.path) == cwd), None)
        if match:
            return match
        worktrees_suffix = os.path.join(".claude", "worktrees") + os.sep
        for candidate in all_projects:
            expanded = os.path.expanduser(candidate.path)
            if cwd.startswith(os.path.join(expanded, worktrees_suffix)):
                return candidate
        return None
