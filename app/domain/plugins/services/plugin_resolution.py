from typing import Any


def effective_enabled(global_active: bool, project_override: bool | None) -> bool:
    if project_override is not None:
        return project_override
    return global_active


def has_project_override(project_override: bool | None, config: dict[str, Any] | None) -> bool:
    if project_override is not None:
        return True
    if not config:
        return False
    return any(value not in (None, "", False) for value in config.values())
