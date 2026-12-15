from typing import Literal

from pydantic import BaseModel, Field

McpTransportLiteral = Literal["stdio", "http"]
McpProviderLiteral = Literal["claude", "codex", "gemini"]
McpSourceLiteral = Literal["user", "plugin"]


class McpServerStoreRequest(BaseModel):
    name: str
    transport: McpTransportLiteral = "stdio"
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    url: str | None = None
    env: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    providers: list[McpProviderLiteral] | None = None
    source: McpSourceLiteral = "user"


class McpServerUpdateRequest(BaseModel):
    name: str | None = None
    transport: McpTransportLiteral | None = None
    command: str | None = None
    args: list[str] | None = None
    url: str | None = None
    env: dict[str, str] | None = None
    enabled: bool | None = None
    providers: list[McpProviderLiteral] | None = None
    source: McpSourceLiteral | None = None


class ProjectMcpServerUpdateRequest(BaseModel):
    enabled: bool | None = None
    name: str | None = None
    transport: McpTransportLiteral | None = None
    command: str | None = None
    args: list[str] | None = None
    url: str | None = None
    env: dict[str, str] | None = None
    providers: list[McpProviderLiteral] | None = None
    source: McpSourceLiteral | None = None
