from pydantic import BaseModel


class Repository(BaseModel):
    full_name: str


class Base(BaseModel):
    ref: str


class Head(BaseModel):
    sha: str


class PullRequest(BaseModel):
    number: int
    title: str
    html_url: str
    merged: bool = False
    base: Base
    head: Head


class PullRequestEvent(BaseModel):
    action: str
    pull_request: PullRequest
    repository: Repository

    @property
    def is_merge(self) -> bool:
        return self.action == "closed" and self.pull_request.merged

    @property
    def merged_sha(self) -> str:
        return self.pull_request.head.sha
