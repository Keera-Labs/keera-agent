from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi_startkit.fastapi.exceptions import ValidationExceptionHandler
from fastapi_startkit.masoniteorm.exceptions import ModelNotFoundException

from app.exceptions.agent_question_conflict_error import AgentQuestionConflictError
from app.exceptions.validation_errors import GENERAL_FIELD, ValidationFailedError


async def model_not_found_handler(request: Request, exc: ModelNotFoundException) -> JSONResponse:
    """Map a failed find_or_fail() lookup to a 404 instead of an unhandled 500.

    Controllers standardize on find_or_fail() for existence checks; without this
    handler the raised ModelNotFoundException falls through to the generic 500
    path. Registering it globally keeps the "missing record → 404" contract in
    one place so individual controllers don't each re-implement the check.
    """
    return JSONResponse({"error": str(exc)}, status_code=404)


async def agent_question_conflict_handler(
    request: Request, exc: AgentQuestionConflictError
) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=409)


async def validation_failed_handler(request: Request, exc: ValidationFailedError) -> JSONResponse:
    return JSONResponse({"message": exc.message, "errors": exc.errors}, status_code=422)


PYDANTIC_VALUE_ERROR_PREFIX = "Value error, "


def request_validation_errors(exc: RequestValidationError) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {}
    for error in exc.errors():
        field = ".".join(str(part) for part in error["loc"][1:]) or GENERAL_FIELD
        message = error["msg"].removeprefix(PYDANTIC_VALUE_ERROR_PREFIX)
        errors.setdefault(field, []).append(message)
    return errors


async def request_validation_handler(request: Request, exc: RequestValidationError):
    if not request.url.path.startswith("/api/"):
        return await ValidationExceptionHandler().render(request, exc)
    return await validation_failed_handler(request, ValidationFailedError(request_validation_errors(exc)))


def register_exception_handlers(app) -> None:
    app.add_exception_handler(RequestValidationError, request_validation_handler)
    app.add_exception_handler(ValidationFailedError, validation_failed_handler)
    app.add_exception_handler(ModelNotFoundException, model_not_found_handler)
    app.add_exception_handler(AgentQuestionConflictError, agent_question_conflict_handler)
