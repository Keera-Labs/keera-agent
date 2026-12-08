import os
from typing import Literal, Optional

from fastapi_startkit.mcp import Response, Tool
from pydantic import BaseModel, Field

from app.actions.agent_health_action import agent_health, has_live_session, heartbeat_age
from app.constant.task_status import TERMINAL_STATUSES, canonical_status
from app.models.Agent import Agent
from app.models.Project import Project
from app.models.Task import Task


def _is_project_running(project: Project, agents: list[Agent]) -> bool:
    if getattr(project, "claude_status", None) == "running":
        return True
    return any(
        getattr(agent, "status", None) == "running" or has_live_session(agent) for agent in agents
    )


def _build_project_snapshot(project: Project, agents: list[Agent], tasks: list[Task]) -> dict:
    running = _is_project_running(project, agents)
    active_agents = sum(1 for a in agents if getattr(a, "status", None) == "running")
    waiting_agents = sum(1 for a in agents if getattr(a, "status", None) == "waiting")
    needs_input_agents = sum(1 for a in agents if getattr(a, "status", None) == "needs_input")
    open_tasks = [t for t in tasks if canonical_status(t.status) not in TERMINAL_STATUSES]
    in_progress_tasks = [t for t in open_tasks if canonical_status(t.status) == "in_progress"]
    in_review_tasks = [t for t in open_tasks if canonical_status(t.status) == "in_review"]
    blocked_tasks = [t for t in open_tasks if canonical_status(t.status) == "blocked"]
    return {
        "project": project,
        "running": running,
        "agents": agents,
        "active_agents": active_agents,
        "waiting_agents": waiting_agents,
        "needs_input_agents": needs_input_agents,
        "open_tasks": open_tasks,
        "in_progress_tasks": in_progress_tasks,
        "in_review_tasks": in_review_tasks,
        "blocked_tasks": blocked_tasks,
    }


async def _load_project_snapshot(project: Project) -> dict:
    agents = (
        await Agent.where("project_id", project.id)
        .where_null("deleted_at")
        .order_by("id", "asc")
        .get()
    )
    tasks = (
        await Task.where("project_id", project.id)
        .where_null("deleted_at")
        .order_by("id", "asc")
        .get()
    )
    return _build_project_snapshot(project, agents, tasks)


async def _load_all_project_snapshots(projects: list[Project]) -> list[dict]:
    all_agents = (
        await Agent.where_not_null("project_id")
        .where_null("deleted_at")
        .order_by("id", "asc")
        .get()
    )
    all_tasks = await Task.where_null("deleted_at").order_by("id", "asc").get()

    agents_by_project: dict[int, list[Agent]] = {}
    for agent in all_agents:
        agents_by_project.setdefault(agent.project_id, []).append(agent)

    tasks_by_project: dict[int, list[Task]] = {}
    for task in all_tasks:
        tasks_by_project.setdefault(task.project_id, []).append(task)

    return [
        _build_project_snapshot(
            project,
            agents_by_project.get(project.id, []),
            tasks_by_project.get(project.id, []),
        )
        for project in projects
    ]


async def _find_project(
    project_id: int | None = None,
    project_slug: str | None = None,
    project_path: str | None = None,
) -> Project | None:
    if project_id is not None:
        return await Project.find(project_id)
    if project_slug:
        return await Project.where("slug", project_slug).first()
    if project_path:
        expanded = os.path.expanduser(project_path).rstrip("/")
        for project in await Project.all():
            if os.path.expanduser(project.path).rstrip("/") == expanded:
                return project
    return None


class ListProjectsInput(BaseModel):
    status: Literal["all", "running", "idle"] = Field(
        default="all",
        description="Filter projects by running state: all, running, or idle.",
    )


class ListProjectsTool(Tool):
    name = "list_projects"
    description = (
        "List all Keera projects with their running status, path, agent counts, and task counts."
    )

    def schema(self):
        return ListProjectsInput

    async def handle(self, arguments: dict) -> Response:
        status_filter = arguments.get("status", "all")
        projects = await Project.order_by("id", "asc").get()
        if not projects:
            return Response.text("No projects registered in Keera.")

        snapshots = await _load_all_project_snapshots(projects)
        running_count = sum(1 for s in snapshots if s["running"])
        idle_count = len(snapshots) - running_count

        if status_filter == "running":
            filtered = [s for s in snapshots if s["running"]]
        elif status_filter == "idle":
            filtered = [s for s in snapshots if not s["running"]]
        else:
            filtered = snapshots

        lines = [f"Projects: {len(snapshots)} total, {running_count} running, {idle_count} idle"]
        if not filtered:
            lines.append(f"No {status_filter} projects found.")
            return Response.text("\n".join(lines))

        for snap in filtered:
            p = snap["project"]
            state = "running" if snap["running"] else "idle"
            lines.append(
                f"  - {p.name} (ID: {p.id}, slug: {p.slug}, status: {state}, path: {p.path}, "
                f"agents: {len(snap['agents'])} total / {snap['active_agents']} running / "
                f"{snap['needs_input_agents']} needs_input, "
                f"tasks: {len(snap['open_tasks'])} open / {len(snap['in_progress_tasks'])} in_progress / "
                f"{len(snap['in_review_tasks'])} in_review)"
            )
        return Response.text("\n".join(lines))


class GetGlobalStatusInput(BaseModel):
    project_id: Optional[int] = Field(
        default=None,
        description="Optional project ID to inspect one project in detail.",
    )
    project_slug: Optional[str] = Field(
        default=None,
        description="Optional project slug to inspect one project in detail.",
    )
    project_path: Optional[str] = Field(
        default=None,
        description="Optional project directory path to inspect one project in detail.",
    )


class GetGlobalStatusTool(Tool):
    name = "get_global_status"
    description = (
        "Get a global status overview across all Keera projects (running projects, active agents, "
        "and open tasks), or detailed status for one project."
    )

    def schema(self):
        return GetGlobalStatusInput

    async def handle(self, arguments: dict) -> Response:
        project_id = arguments.get("project_id")
        project_slug = arguments.get("project_slug")
        project_path = arguments.get("project_path")

        if project_id is not None or project_slug or project_path:
            project = await _find_project(project_id, project_slug, project_path)
            if not project:
                return Response.text("Error: project not found.")
            snap = await _load_project_snapshot(project)
            return Response.text(_format_project_detail(snap))

        projects = await Project.order_by("id", "asc").get()
        if not projects:
            return Response.text("Global status: 0 projects registered in Keera.")

        snapshots = await _load_all_project_snapshots(projects)
        running_projects = sum(1 for s in snapshots if s["running"])
        total_agents = sum(len(s["agents"]) for s in snapshots)
        active_agents = sum(s["active_agents"] for s in snapshots)
        waiting_agents = sum(s["waiting_agents"] for s in snapshots)
        needs_input_agents = sum(s["needs_input_agents"] for s in snapshots)
        open_tasks = sum(len(s["open_tasks"]) for s in snapshots)
        in_progress_tasks = sum(len(s["in_progress_tasks"]) for s in snapshots)
        in_review_tasks = sum(len(s["in_review_tasks"]) for s in snapshots)
        blocked_tasks = sum(len(s["blocked_tasks"]) for s in snapshots)

        lines = [
            "Global Keera Status",
            f"Projects: {len(snapshots)} total, {running_projects} running, {len(snapshots) - running_projects} idle",
            f"Agents: {total_agents} total, {active_agents} running, {waiting_agents} waiting, {needs_input_agents} needs_input",
            f"Tasks: {open_tasks} open ({in_progress_tasks} in_progress, {in_review_tasks} in_review, {blocked_tasks} blocked)",
            "",
        ]
        for snap in snapshots:
            lines.append(_format_project_detail(snap))
            lines.append("")
        return Response.text("\n".join(lines).rstrip())


def _format_project_detail(snap: dict) -> str:
    p = snap["project"]
    state = "running" if snap["running"] else "idle"
    lines = [
        f"Project '{p.name}' (ID: {p.id}, slug: {p.slug}, status: {state}, path: {p.path})",
        f"  Agents ({len(snap['agents'])}):",
    ]
    if not snap["agents"]:
        lines.append("    (none)")
    else:
        for agent in snap["agents"]:
            health = agent_health(agent, has_live_session(agent))
            lines.append(
                f"    - {agent.name} (ID: {agent.id}, type: {agent.agent_type}, "
                f"provider: {agent.provider}, status: {agent.status}, health: {health}, "
                f"last heartbeat: {heartbeat_age(agent)})"
            )
    lines.append(f"  Open tasks ({len(snap['open_tasks'])}):")
    if not snap["open_tasks"]:
        lines.append("    (none)")
    else:
        for task in snap["open_tasks"]:
            lines.append(
                f"    - [{task.status}] #{task.id} {task.title or task.body} ({task.priority or 'medium'})"
            )
    return "\n".join(lines)


PROJECT_TOOLS = [
    ListProjectsTool,
    GetGlobalStatusTool,
]
