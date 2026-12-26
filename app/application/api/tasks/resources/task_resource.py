from fastapi_startkit.jsonapi import JsonResource

from app.domain.tasks.constants.task_status import display_status
from app.domain.tasks.models import REVIEW_FIELDS, Task
from app.utils.json_utils import parse_json_list

_JSON_FIELDS = ("assignees", "acceptance_criteria", "testing_methods", "validation_steps")


class TaskResource(JsonResource[Task]):
    def to_attributes(self) -> dict:
        data = self.model.serialize()
        for field in _JSON_FIELDS:
            data[field] = parse_json_list(data.get(field))
        for field in (*REVIEW_FIELDS, "completed_at"):
            data.setdefault(field, None)
        data["state"] = data.get("status")
        data["status"] = display_status(data.get("status"))
        return data
