from fastapi_startkit.jsonapi import JsonResource

from app.domain.workflows.models.workflow import Workflow, parse_steps


class WorkflowResource(JsonResource[Workflow]):
    def to_attributes(self) -> dict:
        data = self.model.serialize()
        data["steps"] = parse_steps(data.get("steps"))
        data["is_builtin"] = bool(data.get("is_builtin"))
        data["is_default"] = bool(data.get("is_default"))
        data["description"] = data.get("description") or ""
        for field in ("created_at", "updated_at"):
            value = data.get(field)
            if value is not None and not isinstance(value, str):
                data[field] = value.isoformat() if hasattr(value, "isoformat") else str(value)
        return data
