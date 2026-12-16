import os
import re
import subprocess
import sys

from fastapi import File, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi_startkit.masoniteorm.exceptions import ModelNotFoundException
from fastapi_startkit.storage.storage import Storage

from app.actions.claude_hook_action import ClaudeHookAction
from app.actions.mcp_setting_write_action import McpSettingWriteAction
from app.events.sidebar_events import SidebarScope, broadcast_sidebar_changed
from app.infrastructure.services.vcs.git.probe import probe_git_directory
from app.models.AgentMessage import AgentMessage
from app.models.Project import Project


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))


PROJECTS_PER_PAGE_MAX = 10
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _serialize_project(project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "slug": project.slug,
        "path": project.path,
        "language": project.language,
        "workspace_id": int(project.workspace_id) if project.workspace_id is not None else None,
        "claude_status": project.claude_status,
        "color": getattr(project, "color", None),
        "base_branch": getattr(project, "base_branch", None),
        "worktrees_dir": getattr(project, "worktrees_dir", None),
        "worktree_copy_paths": project.worktree_copy_paths or [],
    }


def _optional_trimmed_string(value: object, field_label: str) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, f"{field_label} must be a string"
    return value.strip() or None, None


def _optional_hex_color(value: object) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "Color must be a hex value like #2F6FB0"
    cleaned = value.strip()
    if not cleaned:
        return None, None
    if not HEX_COLOR_RE.match(cleaned):
        return None, "Color must be a hex value like #2F6FB0"
    return cleaned, None


def _int_param(
    request: Request, name: str, default: int, minimum: int = 1, maximum: int | None = None
) -> int:
    try:
        value = max(minimum, int(request.query_params.get(name, default)))
    except (TypeError, ValueError):
        value = default
    return min(value, maximum) if maximum is not None else value


async def index(request: Request):
    per_page = _int_param(request, "per_page", PROJECTS_PER_PAGE_MAX, maximum=PROJECTS_PER_PAGE_MAX)
    page = _int_param(request, "page", 1)
    workspace_id_raw = request.query_params.get("workspace_id")

    # The sidebar lists visible projects only; search passes include_hidden to reach every one.
    if request.query_params.get("include_hidden") in ("1", "true"):
        query = Project.order_by_raw("last_opened_at IS NULL, last_opened_at DESC, id DESC")
    else:
        query = Project.in_sidebar()
    if workspace_id_raw is not None:
        try:
            query = query.where("workspace_id", int(workspace_id_raw))
        except ValueError:
            return JSONResponse({"error": "workspace_id must be an integer"}, status_code=422)

    projects = await query.paginate(per_page, page)

    return JSONResponse([_serialize_project(p) for p in projects])


async def validate_path(request: Request):
    path = request.query_params.get("path", "").strip()
    if not path:
        return JSONResponse(
            {
                "exists": False,
                "expanded": "",
                "is_git": False,
                "has_commits": False,
                "branch": None,
                "remote": None,
            }
        )
    expanded = os.path.expanduser(path)
    exists = os.path.isdir(expanded)
    if not exists:
        return JSONResponse(
            {
                "exists": False,
                "expanded": expanded,
                "is_git": False,
                "has_commits": False,
                "branch": None,
                "remote": None,
            }
        )
    git_info = await probe_git_directory(expanded)
    return JSONResponse(
        {
            "exists": True,
            "expanded": expanded,
            "is_git": git_info.is_git,
            "has_commits": git_info.has_commits,
            "branch": git_info.branch,
            "remote": git_info.remote,
        }
    )


async def update(request: Request, project_id: int):
    body = await request.json()
    is_inertia = request.headers.get("X-Inertia") == "true"

    try:
        project = await Project.find_or_fail(project_id)
    except ModelNotFoundException:
        if is_inertia:
            return _inertia_error(request, {"_": "Project not found"}, 404)
        return JSONResponse({"error": "Project not found"}, status_code=404)

    if "name" in body:
        raw_name = body["name"]
        new_name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not new_name:
            if is_inertia:
                return _inertia_error(request, {"_": "Name is required"}, 422)
            return JSONResponse({"error": "Name is required"}, status_code=422)
        if new_name != project.name:
            existing = await Project.where("name", new_name).first()
            if existing and existing.id != project.id:
                if is_inertia:
                    return _inertia_error(
                        request, {"_": "A project with that name already exists"}, 409
                    )
                return JSONResponse(
                    {"error": "A project with that name already exists"}, status_code=409
                )
            project.name = new_name

    if "workspace_id" in body:
        project.workspace_id = body["workspace_id"]

    if "color" in body:
        parsed_color, color_error = _optional_hex_color(body["color"])
        if color_error:
            if is_inertia:
                return _inertia_error(request, {"_": color_error}, 422)
            return JSONResponse({"error": color_error}, status_code=422)
        project.color = parsed_color

    if "base_branch" in body:
        parsed_branch, branch_error = _optional_trimmed_string(body["base_branch"], "Base branch")
        if branch_error:
            if is_inertia:
                return _inertia_error(request, {"_": branch_error}, 422)
            return JSONResponse({"error": branch_error}, status_code=422)
        project.base_branch = parsed_branch

    if "worktrees_dir" in body:
        parsed_dir, dir_error = _optional_trimmed_string(body["worktrees_dir"], "Worktrees folder")
        if dir_error:
            if is_inertia:
                return _inertia_error(request, {"_": dir_error}, 422)
            return JSONResponse({"error": dir_error}, status_code=422)
        project.worktrees_dir = parsed_dir

    path_changed = False
    if "path" in body:
        new_path = (body.get("path") or "").strip()
        if not new_path:
            if is_inertia:
                return _inertia_error(request, {"_": "Path is required"}, 422)
            return JSONResponse({"error": "Path is required"}, status_code=422)
        if new_path != project.path:
            expanded = os.path.expanduser(new_path)
            if not os.path.isdir(expanded):
                if is_inertia:
                    return _inertia_error(request, {"_": "Directory does not exist"}, 422)
                return JSONResponse({"error": "Directory does not exist"}, status_code=422)
            project.path = new_path
            ClaudeHookAction.prepare(expanded).execute()
            path_changed = True

    await project.save()
    await broadcast_sidebar_changed(SidebarScope.PROJECTS, project.id)

    if path_changed:
        await McpSettingWriteAction.prepare(project.id).execute()

    project_data = _serialize_project(project)

    if is_inertia:
        from fastapi_startkit.inertia.inertia import Inertia

        return Inertia.render("Home", {"updated_project": project_data})

    return JSONResponse(project_data)


async def open_directory(request: Request, project_id: int):
    project = await Project.find_or_fail(project_id)
    path = os.path.expanduser(project.path)
    if not os.path.isdir(path):
        return JSONResponse({"error": "Directory does not exist"}, status_code=422)
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    return JSONResponse({"ok": True})


async def destroy(request: Request, project_id: int):
    await Project.find_or_fail(project_id)
    try:
        # Cascade-delete related records before removing the project
        from app.models.Command import Command
        from app.models.Task import Task
        from app.models.TaskDependency import TaskDependency
        from app.models.TaskEvent import TaskEvent

        task_ids = [task.id for task in await Task.where("project_id", project_id).get()]
        if task_ids:
            await TaskEvent.where_in("task_id", task_ids).delete()
            await TaskDependency.where_in("task_id", task_ids).delete()
            await TaskDependency.where_in("depends_on_task_id", task_ids).delete()
        await Task.where("project_id", project_id).delete()
        await Command.where("project_id", project_id).delete()
        await AgentMessage.where("receiver_project_id", project_id).delete()
        await AgentMessage.where("sender_project_id", project_id).delete()
        await Project.where("id", project_id).delete()
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    await broadcast_sidebar_changed(SidebarScope.PROJECTS, project_id)
    return JSONResponse({"ok": True})


async def upload_image(request: Request, project_id: int, file: UploadFile = File(...)):
    await Project.find_or_fail(project_id)

    if not file.content_type or not file.content_type.startswith("image/"):
        return JSONResponse({"error": "Only image files are supported"}, status_code=422)

    filename = file.filename or "image"
    base, ext = os.path.splitext(filename)
    rel_path = f"uploads/{project_id}/{filename}"
    driver = Storage.disk("local")
    counter = 1
    while driver.exists(rel_path):
        rel_path = f"uploads/{project_id}/{base}_{counter}{ext}"
        counter += 1

    content = await file.read()
    driver.put(rel_path, content)

    return JSONResponse({"path": driver.get_path(rel_path)})


def _inertia_error(request: Request, errors: dict, status: int) -> JSONResponse:
    from fastapi_startkit.inertia.inertia import Inertia

    return JSONResponse(
        content={
            "component": "Home",
            "props": {"errors": errors},
            "url": str(request.url.path),
            "version": Inertia.get_version() or "",
        },
        status_code=status,
        headers={"X-Inertia": "true"},
    )


async def store(request: Request):
    body = await request.json()
    is_inertia = request.headers.get("X-Inertia") == "true"

    name = (body.get("name") or "").strip()
    path = (body.get("path") or "").strip()
    language = (body.get("language") or "Unknown").strip()
    workspace_id = body.get("workspace_id") or None
    create_dir = bool(body.get("create_dir", False))

    if not name or not path:
        if is_inertia:
            return _inertia_error(request, {"_": "name and path are required"}, 422)
        return JSONResponse(
            {
                "error": "name and path are required",
                "errors": {"error": "name and path are required"},
            },
            status_code=422,
        )

    existing = await Project.where("name", name).first()
    if existing:
        if is_inertia:
            return _inertia_error(request, {"_": "A project with that name already exists"}, 409)
        return JSONResponse({"error": "A project with that name already exists"}, status_code=409)

    expanded_path = os.path.expanduser(path)
    if not os.path.isdir(expanded_path):
        if not create_dir:
            if is_inertia:
                return _inertia_error(request, {"path_not_found": expanded_path}, 422)
            return JSONResponse(
                {
                    "error": "path_not_found",
                    "expanded": expanded_path,
                    "errors": {"error": "path_not_found", "expanded": expanded_path},
                },
                status_code=422,
            )
        os.makedirs(expanded_path, exist_ok=True)

    parsed_color, color_error = _optional_hex_color(body.get("color"))
    if color_error:
        if is_inertia:
            return _inertia_error(request, {"_": color_error}, 422)
        return JSONResponse({"error": color_error}, status_code=422)

    parsed_branch, branch_error = _optional_trimmed_string(body.get("base_branch"), "Base branch")
    if branch_error:
        if is_inertia:
            return _inertia_error(request, {"_": branch_error}, 422)
        return JSONResponse({"error": branch_error}, status_code=422)

    parsed_worktrees_dir, dir_error = _optional_trimmed_string(
        body.get("worktrees_dir"), "Worktrees folder"
    )
    if dir_error:
        if is_inertia:
            return _inertia_error(request, {"_": dir_error}, 422)
        return JSONResponse({"error": dir_error}, status_code=422)

    project = await Project.create(
        {
            "name": name,
            "slug": slugify(name),
            "path": path,
            "language": language,
            "workspace_id": workspace_id,
            "color": parsed_color,
            "base_branch": parsed_branch,
            "worktrees_dir": parsed_worktrees_dir,
            "last_opened_at": Project.now(),
        }
    )

    ClaudeHookAction.prepare(expanded_path).execute()
    await McpSettingWriteAction.prepare(project.id).execute()

    # Create a default PM agent for every new project
    import json as _json

    from app.models.Agent import Agent
    from app.services.permissions.permission import read_default_permissions
    from app.utils.system_prompts import default_system_prompt

    _dp = read_default_permissions()
    await Agent.create(
        {
            "project_id": project.id,
            "name": "PM",
            "agent_type": "pm",
            "description": "Project manager agent that coordinates work across the team.",
            "provider": "codex",
            "model": "gpt-5.6-terra",
            "system_prompt": default_system_prompt("pm"),
            "permissions_allow": _json.dumps(_dp.get("allow", [])),
            "permissions_deny": _json.dumps(_dp.get("deny", [])),
            "status": "idle",
            "has_session": False,
            "use_worktree": False,
        }
    )

    await broadcast_sidebar_changed(SidebarScope.PROJECTS, project.id)

    project_data = _serialize_project(project)

    if is_inertia:
        from fastapi_startkit.inertia.inertia import Inertia

        return Inertia.render("Home", {"new_project": project_data})

    return JSONResponse(project_data, status_code=201)
