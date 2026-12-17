from fastapi import Request
from fastapi_startkit.inertia.inertia import Inertia

from app.constant.task_status import display_status
from app.controllers.project_controller import slugify
from app.models.Project import Project
from app.models.Task import REVIEW_FIELDS, Task
from app.utils.json_utils import parse_json_list


def _serialize(t: Task) -> dict:
    return {
        "id": t.id,
        "project_id": t.project_id,
        "title": t.title,
        "body": t.body,
        "priority": t.priority or "medium",
        "assignees": parse_json_list(t.assignees),
        "acceptance_criteria": parse_json_list(t.acceptance_criteria),
        "testing_methods": parse_json_list(t.testing_methods),
        "validation_steps": parse_json_list(t.validation_steps),
        "status": display_status(t.status),
        "state": t.status,
        **{field: getattr(t, field, None) for field in REVIEW_FIELDS},
        "completed_at": t.completed_at,
        "created_at": str(t.created_at),
    }


async def tasks_page(request: Request, project: str):
    projects = await Project.all()
    proj = next((p for p in projects if slugify(p.name) == project), None)
    tasks = []
    if proj:
        raw = await Task.where("project_id", proj.id).where_null("deleted_at").get()
        tasks = [_serialize(t) for t in raw]
    return Inertia.render(
        "Tasks",
        {
            "project": project,
            "project_id": proj.id if proj else None,
            "tasks": tasks,
        },
    )
