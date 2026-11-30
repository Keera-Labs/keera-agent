from typing import Annotated

from fastapi import Header, Request
from fastapi.responses import JSONResponse
from fastapi_startkit import Config

from app.infrastructure.services.code_host.github_webhook import is_valid_signature


async def store(
    request: Request,
    x_hub_signature_256: Annotated[str | None, Header()] = None,
    x_github_event: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    body = await request.body()
    secret = Config.get("fastapi.github_webhook_secret")
    if not is_valid_signature(secret, body, x_hub_signature_256):
        return JSONResponse({"error": "Invalid webhook signature."}, status_code=401)
    return JSONResponse({"data": {"event": x_github_event}})
