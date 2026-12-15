import json

from app.domain.plugins.repositories.project_plugin_repository import ProjectPluginRepository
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
    return count


class SettingsSummaryRepository:
    async def project_override_counts(self) -> list[dict]:
        projects = await Project.order_by("id", "asc").get()
        templates = await AgentTemplate.where_not_null("project_id").get()
        plugin_counts = await ProjectPluginRepository().override_counts_by_project()

        template_counts: dict[int, int] = {}
        for template in templates:
            project_id = getattr(template, "project_id", None)
            if project_id is not None:
                key = int(project_id)
                template_counts[key] = template_counts.get(key, 0) + 1

        summaries: list[dict] = []
        for project in projects:
            general_count = _general_override_count(project)
            agents_count = template_counts.get(int(project.id), 0)
            plugins_count = plugin_counts.get(int(project.id), 0)
            sections = {
                "general": general_count,
                "commands": 0,
                "plugins": plugins_count,
                "agents": agents_count,
                "mcp": 0,
                "workflow": 0,
            }
            summaries.append(
                {
                    "project_id": int(project.id),
                    "slug": project.slug,
                    "custom_count": sum(sections.values()),
                    "sections": sections,
                }
            )
        return summaries
