import json

from app.domain.projects.actions.project_permissions_update_action import (
    ProjectPermissionsUpdateAction,
)
from app.domain.projects.repositories.project_repository import ProjectRepository
from app.requests.permission_request import PermissionRequest
from app.resources.permission_resource import PermissionResource
from app.services.permissions.permission import read_default_permissions


def _parse_rules(raw: str | list | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


async def show(project_id: int):
    project = await ProjectRepository().find_or_fail(project_id)
    if project.permissions_allow is None and project.permissions_deny is None:
        perms = read_default_permissions()
        return PermissionResource(perms.get("allow", []), perms.get("deny", []))
    return PermissionResource(
        _parse_rules(project.permissions_allow),
        _parse_rules(project.permissions_deny),
    )


async def update(body: PermissionRequest, project_id: int):
    await ProjectPermissionsUpdateAction.prepare(project_id, body.allow, body.deny).handle()
    return PermissionResource(body.allow, body.deny)
