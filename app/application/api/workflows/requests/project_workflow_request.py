from typing import Literal

from pydantic import BaseModel

from app.application.api.workflows.requests.workflow_request import WorkflowStepRequest


class ProjectWorkflowUpdateRequest(BaseModel):
    mode: Literal["global", "custom"]
    workflow_id: int | None = None
    custom_steps: list[WorkflowStepRequest] | None = None
