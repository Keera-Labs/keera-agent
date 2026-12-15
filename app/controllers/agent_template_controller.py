from fastapi import Request
from fastapi.responses import JSONResponse

from app.actions.provider_model_validate_action import ProviderModelValidateAction
from app.constant.complexity import DEFAULT_MODEL, TaskComplexity
from app.controllers.global_settings_controller import complexity_model
from app.models.AgentTemplate import AgentTemplate
from app.requests.agent_template_request import (
    AUTO_PROVIDER,
    AgentTemplateStoreRequest,
    AgentTemplateUpdateRequest,
)


def _complexity_tier(value: str | None) -> TaskComplexity:
    if value and value != "auto":
        return TaskComplexity(value)
    return TaskComplexity.MEDIUM


async def _resolve_and_validate_model(
    body: dict, template: AgentTemplate | None = None
) -> JSONResponse | None:
    provider = body.get("provider") or getattr(template, "provider", None) or "claude"
    complexity = body.get("complexity") or getattr(template, "complexity", None) or "auto"

    if provider == AUTO_PROVIDER:
        if template is None and not body.get("model"):
            body["model"] = DEFAULT_MODEL
        return None

    explicit_model = body.get("model")
    if explicit_model is not None:
        model = explicit_model
    elif template is None or "provider" in body or "complexity" in body:
        model = await complexity_model(provider, _complexity_tier(complexity))
        body["model"] = model
    else:
        existing_provider = getattr(template, "provider", None)
        if existing_provider == AUTO_PROVIDER:
            return None
        model = getattr(template, "model", None) or DEFAULT_MODEL

    try:
        await ProviderModelValidateAction(provider, model).execute()
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    return None


def _field_overrides(t: AgentTemplate, source: AgentTemplate | None) -> dict[str, bool]:
    if getattr(t, "project_id", None) is None or source is None:
        return {
            "provider": False,
            "complexity": False,
            "permissions": False,
            "prompt": False,
        }
    return {
        "provider": (getattr(t, "provider", "claude") or "claude")
        != (getattr(source, "provider", "claude") or "claude"),
        "complexity": (getattr(t, "complexity", None) or "auto")
        != (getattr(source, "complexity", None) or "auto"),
        "permissions": bool(getattr(t, "plan_mode", False))
        != bool(getattr(source, "plan_mode", False))
        or bool(getattr(t, "dangerously_skip_permissions", True))
        != bool(getattr(source, "dangerously_skip_permissions", True)),
        "prompt": (getattr(t, "system_prompt", None) or "").strip()
        != (getattr(source, "system_prompt", None) or "").strip(),
    }


def _global_values(source: AgentTemplate | None) -> dict | None:
    if source is None:
        return None
    return {
        "provider": getattr(source, "provider", "claude") or "claude",
        "complexity": getattr(source, "complexity", None) or "auto",
        "plan_mode": bool(getattr(source, "plan_mode", False)),
        "dangerously_skip_permissions": bool(getattr(source, "dangerously_skip_permissions", True)),
        "system_prompt": source.system_prompt,
    }


def _serialize(t: AgentTemplate, source: AgentTemplate | None = None) -> dict:
    project_id = getattr(t, "project_id", None)
    return {
        "id": t.id,
        "name": t.name,
        "description": t.description,
        "agent_type": t.agent_type,
        "system_prompt": t.system_prompt,
        "provider": getattr(t, "provider", "claude"),
        "complexity": getattr(t, "complexity", None) or "auto",
        "model": t.model,
        "permissions_allow": getattr(t, "permissions_allow", None) or [],
        "permissions_deny": getattr(t, "permissions_deny", None) or [],
        "flags": getattr(t, "flags", None) or {},
        "dangerously_skip_permissions": bool(getattr(t, "dangerously_skip_permissions", True)),
        "plan_mode": bool(getattr(t, "plan_mode", False)),
        "is_builtin": bool(getattr(t, "is_builtin", False)),
        "project_id": project_id,
        "source_template_id": getattr(t, "source_template_id", None),
        "is_override": project_id is not None,
        "overrides": _field_overrides(t, source),
        "global_values": _global_values(source),
        "created_at": str(t.created_at) if t.created_at else None,
    }


_COPYABLE_COLUMNS = (
    "name",
    "description",
    "agent_type",
    "system_prompt",
    "provider",
    "complexity",
    "model",
    "flags",
    "permissions_allow",
    "permissions_deny",
    "dangerously_skip_permissions",
    "plan_mode",
)


def _apply_body(template: AgentTemplate, body: dict) -> None:
    if "name" in body:
        template.name = (body["name"] or "").strip()
    if "description" in body:
        template.description = (body["description"] or "").strip() or None
    if "agent_type" in body:
        template.agent_type = (body["agent_type"] or "software_engineer").strip()
    if "system_prompt" in body:
        template.system_prompt = (body["system_prompt"] or "").strip() or None
    if "model" in body and body["model"] is not None:
        template.model = (body["model"] or DEFAULT_MODEL).strip()
    if "provider" in body:
        template.provider = (body["provider"] or "claude").strip()
    if "complexity" in body:
        template.complexity = (body["complexity"] or "auto").strip().lower()
    if "flags" in body:
        template.flags = body["flags"] or {}
    if "permissions_allow" in body:
        template.permissions_allow = body["permissions_allow"] or []
    if "permissions_deny" in body:
        template.permissions_deny = body["permissions_deny"] or []
    if "dangerously_skip_permissions" in body:
        template.dangerously_skip_permissions = bool(body["dangerously_skip_permissions"])
    if "plan_mode" in body:
        template.plan_mode = bool(body["plan_mode"])


def _new_template_fields(body: dict) -> dict:
    return {
        "name": (body.get("name") or "").strip(),
        "description": (body.get("description") or "").strip() or None,
        "agent_type": (body.get("agent_type") or "software_engineer").strip(),
        "provider": (body.get("provider") or "claude").strip(),
        "complexity": (body.get("complexity") or "auto").strip().lower(),
        "model": (body.get("model") or DEFAULT_MODEL).strip(),
        "system_prompt": (body.get("system_prompt") or "").strip() or None,
        "flags": body.get("flags") or {},
        "permissions_allow": body.get("permissions_allow") or [],
        "permissions_deny": body.get("permissions_deny") or [],
        "dangerously_skip_permissions": bool(body.get("dangerously_skip_permissions", True)),
        "plan_mode": bool(body.get("plan_mode", False)),
    }


async def index(request: Request):
    templates = await (
        AgentTemplate.where_null("project_id")
        .order_by("is_builtin", "desc")
        .order_by("name", "asc")
        .get()
    )
    return JSONResponse([_serialize(t) for t in templates])


async def store(request: Request, body: AgentTemplateStoreRequest):
    fields = body.model_dump()
    if error := await _resolve_and_validate_model(fields):
        return error

    template = await AgentTemplate.create(
        {
            **_new_template_fields(fields),
            "is_builtin": False,
            "project_id": None,
            "source_template_id": None,
        }
    )
    return JSONResponse(_serialize(template), status_code=201)


async def update(request: Request, body: AgentTemplateUpdateRequest, template_id: int):
    template = await AgentTemplate.find_or_fail(template_id)

    fields = body.model_dump(exclude_unset=True)
    if error := await _resolve_and_validate_model(fields, template):
        return error
    _apply_body(template, fields)
    await template.save()
    return JSONResponse(_serialize(template))


async def destroy(request: Request, template_id: int):
    template = await AgentTemplate.find_or_fail(template_id)
    if getattr(template, "is_builtin", False):
        return JSONResponse({"error": "Built-in templates cannot be deleted"}, status_code=403)
    await AgentTemplate.where("id", template_id).delete()
    return JSONResponse({"ok": True})


async def sync_defaults(request: Request):
    from app.actions.sync_global_templates_action import SyncGlobalTemplatesAction

    synced = await SyncGlobalTemplatesAction().execute()
    return JSONResponse({"ok": True, "synced": synced})


async def _effective_for_project(
    project_id: int,
) -> list[tuple[AgentTemplate, AgentTemplate | None]]:
    globals_ = await AgentTemplate.where_null("project_id").get()
    overrides = await AgentTemplate.where("project_id", project_id).get()

    override_by_source = {
        o.source_template_id: o for o in overrides if o.source_template_id is not None
    }

    effective: list[tuple[AgentTemplate, AgentTemplate | None]] = [
        (override_by_source[g.id], g) if g.id in override_by_source else (g, g) for g in globals_
    ]
    effective.extend((o, None) for o in overrides if o.source_template_id is None)

    effective.sort(
        key=lambda pair: (
            0 if getattr(pair[0], "is_builtin", False) else 1,
            (pair[0].name or "").lower(),
        )
    )
    return effective


async def project_index(request: Request, project_id: int):
    effective = await _effective_for_project(project_id)
    return JSONResponse([_serialize(t, source) for t, source in effective])


async def project_store(request: Request, body: AgentTemplateStoreRequest, project_id: int):
    fields = body.model_dump()
    if error := await _resolve_and_validate_model(fields):
        return error

    template = await AgentTemplate.create(
        {
            **_new_template_fields(fields),
            "is_builtin": False,
            "project_id": project_id,
            "source_template_id": None,
        }
    )
    return JSONResponse(_serialize(template), status_code=201)


async def project_update(
    request: Request, body: AgentTemplateUpdateRequest, project_id: int, template_id: int
):
    template = await AgentTemplate.find_or_fail(template_id)
    tpl_project = getattr(template, "project_id", None)

    if tpl_project is not None and tpl_project != project_id:
        return JSONResponse({"error": "Template not found"}, status_code=404)

    fields = body.model_dump(exclude_unset=True)

    if tpl_project == project_id:
        if error := await _resolve_and_validate_model(fields, template):
            return error
        _apply_body(template, fields)
        await template.save()
        source = (
            await AgentTemplate.find(template.source_template_id)
            if template.source_template_id is not None
            else None
        )
        return JSONResponse(_serialize(template, source))

    existing = await (
        AgentTemplate.where("project_id", project_id)
        .where("source_template_id", template.id)
        .first()
    )
    if error := await _resolve_and_validate_model(fields, existing or template):
        return error

    if existing:
        _apply_body(existing, fields)
        await existing.save()
        return JSONResponse(_serialize(existing, template))

    copied_fields = {col: getattr(template, col, None) for col in _COPYABLE_COLUMNS}
    override = AgentTemplate()
    for key, value in copied_fields.items():
        setattr(override, key, value)
    override.is_builtin = False
    override.project_id = project_id
    override.source_template_id = template.id
    _apply_body(override, fields)
    await override.save()
    return JSONResponse(_serialize(override, template), status_code=201)


async def project_destroy(request: Request, project_id: int, template_id: int):
    template = await AgentTemplate.find_or_fail(template_id)
    if getattr(template, "project_id", None) != project_id:
        return JSONResponse({"error": "Template not found"}, status_code=404)
    await AgentTemplate.where("id", template_id).delete()
    return JSONResponse({"ok": True})


async def project_reset(request: Request, project_id: int):
    removed = await AgentTemplate.where("project_id", project_id).count()
    await AgentTemplate.where("project_id", project_id).delete()
    return JSONResponse({"ok": True, "removed": removed})
