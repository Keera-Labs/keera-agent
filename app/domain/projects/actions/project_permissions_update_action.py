import json

from app.domain.projects.repositories.project_repository import ProjectRepository
from app.models.Agent import Agent
from app.models.Project import Project


class ProjectPermissionsUpdateAction:
    def __init__(self, project_id: int, allow: list[str], deny: list[str]) -> None:
        self.project_id = project_id
        self.allow = allow
        self.deny = deny
        self.projects = ProjectRepository()

    @staticmethod
    def prepare(
        project_id: int, allow: list[str], deny: list[str]
    ) -> "ProjectPermissionsUpdateAction":
        return ProjectPermissionsUpdateAction(project_id, allow, deny)

    async def handle(self) -> Project:
        project = await self.projects.find_or_fail(self.project_id)
        allow_json = json.dumps(self.allow)
        deny_json = json.dumps(self.deny)
        project.permissions_allow = allow_json
        project.permissions_deny = deny_json
        await project.save()

        agents = await Agent.where("project_id", project.id).get()
        for agent in agents:
            agent.permissions_allow = allow_json
            agent.permissions_deny = deny_json
            await agent.save()

        return project
