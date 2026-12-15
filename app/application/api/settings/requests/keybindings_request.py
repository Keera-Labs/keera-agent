from pydantic import BaseModel, ConfigDict


class KeybindingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overrides: dict[str, str]
