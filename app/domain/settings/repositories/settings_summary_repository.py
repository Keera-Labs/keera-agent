import json

from app.domain.plugins.repositories.project_plugin_repository import ProjectPluginRepository
from app.domain.settings.models import McpServer, ProjectMcpOverride
from app.domain.workflows.repositories.project_workflow_repository import ProjectWorkflowRepository
from app.domain.workflows.repositories.workflow_repository import WorkflowRepository
from app.domain.workflows.services.workflow_resolver import resolve_effective_workflow
from app.models.AgentTemplate import AgentTemplate
from app.models.Project import Project


def _has_permission_rules(raw: str | None) -> bool:
    if not raw or not raw.strip():
        return False
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return True
    if isinstance(parsed, list):
        return len(parsed) > 0
    return bool(parsed)


def _general_override_count(project: Project) -> int:
    count = 0
    if project.system_prompt and project.system_prompt.strip():
        count += 1
    if project.task_rules and project.task_rules.strip():
        count += 1
    if _has_permission_rules(project.permissions_allow):
        count += 1
    if _has_permission_rules(project.permissions_deny):
        count += 1
    if getattr(project, "base_branch", None) and project.base_branch.strip():
        count += 1
    return count


class SettingsSummaryRepository:
    async def project_override_counts(self) -> list[dict]:
        projects = await Project.order_by("id", "asc").get()
        templates = await AgentTemplate.where_not_null("project_id").get()
        project_mcp_servers = await McpServer.where_not_null("project_id").get()
        mcp_overrides = await ProjectMcpOverride.all()
        workflows = await WorkflowRepository().all()
        workflow_overrides = await ProjectWorkflowRepository().all_overrides()
        plugin_counts = await ProjectPluginRepository().override_counts_by_project()

        template_counts: dict[int, int] = {}
        for template in templates:
            project_id = getattr(template, "project_id", None)
            if project_id is not None:
                key = int(project_id)
                template_counts[key] = template_counts.get(key, 0) + 1

        mcp_counts: dict[int, int] = {}
        for server in project_mcp_servers:
            project_id = getattr(server, "project_id", None)
            if project_id is not None:
                key = int(project_id)
                mcp_counts[key] = mcp_counts.get(key, 0) + 1
        for override in mcp_overrides:
            project_id = getattr(override, "project_id", None)
            if project_id is not None:
                key = int(project_id)
                mcp_counts[key] = mcp_counts.get(key, 0) + 1

        workflow_by_project_id = {
            int(override.project_id): override for override in workflow_overrides
        }

        summaries: list[dict] = []
        for project in projects:
            project_id = int(project.id)
            general_count = _general_override_count(project)
            agents_count = template_counts.get(project_id, 0)
            mcp_count = mcp_counts.get(project_id, 0)
            plugins_count = plugin_counts.get(project_id, 0)
            resolved_workflow = resolve_effective_workflow(
                project_id,
                workflow_by_project_id.get(project_id),
                workflows,
            )
            workflow_count = 1 if resolved_workflow.is_override else 0
            sections = {
                "general": general_count,
                "commands": 0,
                "plugins": plugins_count,
                "agents": agents_count,
                "mcp": mcp_count,
                "workflow": workflow_count,
            }
            summaries.append(
                {
                    "project_id": project_id,
                    "slug": project.slug,
                    "custom_count": sum(sections.values()),
                    "sections": sections,
                }
            )
        return summaries
