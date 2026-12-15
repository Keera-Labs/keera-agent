import json

from fastapi_startkit.masoniteorm import Model
from fastapi_startkit.masoniteorm.models.caster import BaseCast

from app.domain.workflows.models.workflow import parse_steps
from app.models.casts import NullableInt


class NullableJsonList(BaseCast):
    def get(self, value):
        if value is None:
            return None
        return parse_steps(value)

    def set(self, value):
        if value is None:
            return None
        if isinstance(value, str):
            return value
        return json.dumps(value)


class ProjectWorkflow(Model):
    __table__ = "project_workflows"

    id: int
    project_id: int
    mode: str
    workflow_id: NullableInt
    custom_steps: NullableJsonList
    created_at: str | None
    updated_at: str | None

    def normalized_custom_steps(self) -> list[dict] | None:
        if self.custom_steps is None:
            return None
        return parse_steps(self.custom_steps)
