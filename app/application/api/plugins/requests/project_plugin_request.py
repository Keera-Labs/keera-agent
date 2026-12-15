from typing import Any

from pydantic import BaseModel


class ProjectPluginUpdateRequest(BaseModel):
    enabled: bool | None = None
    config: dict[str, Any] | None = None
