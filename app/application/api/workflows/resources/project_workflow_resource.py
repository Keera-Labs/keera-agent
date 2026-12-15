from app.domain.workflows.services.workflow_resolver import ResolvedWorkflow


def serialize_resolved_workflow(resolved: ResolvedWorkflow) -> dict:
    return {
        "project_id": resolved.project_id,
        "mode": resolved.mode,
        "source": resolved.source,
        "is_override": resolved.is_override,
        "workflow_id": int(resolved.workflow.id) if resolved.workflow else None,
        "workflow_slug": resolved.workflow.slug if resolved.workflow else None,
        "workflow_name": resolved.workflow.name if resolved.workflow else None,
        "steps": resolved.steps,
    }
