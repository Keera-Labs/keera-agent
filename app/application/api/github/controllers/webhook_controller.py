from typing import Annotated

from fastapi import Header, Request
from fastapi.responses import JSONResponse
from fastapi_startkit import Config

from app.application.api.github.requests.pull_request_event import PullRequestEvent
from app.domain.tasks.actions.github_merge_action import GithubMergeAction, MergedPullRequest
from app.infrastructure.services.code_host.github_webhook import is_valid_signature
from app.models.GithubWebhookDelivery import GithubWebhookDelivery

PULL_REQUEST_EVENT = "pull_request"


async def store(
    request: Request,
    x_hub_signature_256: Annotated[str | None, Header()] = None,
    x_github_event: Annotated[str | None, Header()] = None,
    x_github_delivery: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    body = await request.body()
    secret = Config.get("fastapi.github_webhook_secret")
    if not is_valid_signature(secret, body, x_hub_signature_256):
        return JSONResponse({"error": "Invalid webhook signature."}, status_code=401)
    if x_github_event != PULL_REQUEST_EVENT:
        return _accepted(x_github_event, [])
    event = PullRequestEvent.model_validate_json(body)
    if not event.is_merge or await _already_delivered(x_github_delivery):
        return _accepted(x_github_event, [])
    pull_request = event.pull_request
    task_ids = await GithubMergeAction.prepare(
        MergedPullRequest(
            number=pull_request.number,
            title=pull_request.title,
            url=pull_request.html_url,
            head_sha=event.merged_sha,
            base_branch=pull_request.base.ref,
        )
    ).handle()
    await _remember_delivery(x_github_delivery)
    return _accepted(x_github_event, task_ids)


def _accepted(event: str | None, task_ids: list[int]) -> JSONResponse:
    return JSONResponse({"data": {"event": event, "tasks": task_ids}})


async def _already_delivered(delivery_id: str | None) -> bool:
    if not delivery_id:
        return False
    return await GithubWebhookDelivery.where("delivery_id", delivery_id).first() is not None


async def _remember_delivery(delivery_id: str | None) -> None:
    if delivery_id:
        await GithubWebhookDelivery.create({"delivery_id": delivery_id})
