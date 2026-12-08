from typing import Optional

from pydantic import BaseModel


class EngineeringManagerUpdateRequest(BaseModel):
    working_directory: Optional[str] = None
    system_prompt: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    thinking_level: Optional[str] = None
    dangerously_skip_permissions: Optional[bool] = None
    create_directory: bool = False
