from pydantic import BaseModel, Field


class WorkflowStepRequest(BaseModel):
    id: str = ""
    name: str
    role: str
    pass_condition: str
    fail_action: str | None = None


class WorkflowStoreRequest(BaseModel):
    name: str
    slug: str | None = None
    description: str = ""
    steps: list[WorkflowStepRequest] = Field(default_factory=list)
    is_default: bool = False


class WorkflowUpdateRequest(BaseModel):
    name: str | None = None
    slug: str | None = None
    description: str | None = None
    steps: list[WorkflowStepRequest] | None = None
    is_default: bool | None = None
