import json

from fastapi_startkit.masoniteorm import Model


def parse_steps(raw) -> list[dict]:
    if isinstance(raw, list):
        return raw
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return []
    return parsed if isinstance(parsed, list) else []


class Workflow(Model):
    __table__ = "workflows"

    id: int
    slug: str
    name: str
    description: str | None
    steps: list
    is_builtin: bool
    is_default: bool
    created_at: str | None
    updated_at: str | None

    def normalized_steps(self) -> list[dict]:
        return parse_steps(self.steps)
