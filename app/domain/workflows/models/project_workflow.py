from fastapi_startkit.masoniteorm import Model

from app.domain.workflows.models.workflow import parse_steps
from app.models.casts import JsonCast, NullableInt


class NullableJsonList(JsonCast):
    def get(self, value):
        if value is None:
            return None
        return parse_steps(value)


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
