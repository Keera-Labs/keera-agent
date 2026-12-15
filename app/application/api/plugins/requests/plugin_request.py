from pydantic import BaseModel


class PluginStoreRequest(BaseModel):
    path: str
