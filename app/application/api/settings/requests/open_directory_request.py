from pydantic import BaseModel


class SettingsOpenDirectoryRequest(BaseModel):
    path: str
