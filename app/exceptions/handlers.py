from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi_startkit.masoniteorm.exceptions import ModelNotFoundException

from app.domain.agents.exceptions import EngineeringManagerValidationError
from app.domain.plugins.exceptions import (
    PluginConflictError,
    PluginNotFoundError,
    PluginValidationError,
)
from app.domain.settings.exceptions import (
    McpServerConflictError,
    McpServerValidationError,
    SettingsValidationError,
    TerminalSettingsValidationError,
)
from app.domain.workflows.exceptions import WorkflowConflictError, WorkflowValidationError
from app.exceptions.agent_question_conflict_error import AgentQuestionConflictError
from app.exceptions.agent_question_invalid_answer_error import AgentQuestionInvalidAnswerError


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


async def agent_question_invalid_answer_handler(
    request: Request, exc: AgentQuestionInvalidAnswerError
) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=422)


async def engineering_manager_validation_handler(
    request: Request, exc: EngineeringManagerValidationError
) -> JSONResponse:
    message = str(exc)
    return JSONResponse({"error": message, "errors": {"error": message}}, status_code=422)


async def mcp_server_validation_handler(
    request: Request, exc: McpServerValidationError
) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=422)


async def mcp_server_conflict_handler(
    request: Request, exc: McpServerConflictError
) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=409)


async def workflow_validation_handler(
    request: Request, exc: WorkflowValidationError
) -> JSONResponse:
    message = str(exc)
    return JSONResponse({"error": message, "errors": {"error": message}}, status_code=422)


async def settings_validation_handler(
    request: Request, exc: SettingsValidationError
) -> JSONResponse:
    message = str(exc)
    return JSONResponse({"error": message, "errors": {"error": message}}, status_code=422)


async def workflow_conflict_handler(request: Request, exc: WorkflowConflictError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=409)


async def terminal_settings_validation_handler(
    request: Request, exc: TerminalSettingsValidationError
) -> JSONResponse:
    return JSONResponse({"error": exc.message, "errors": exc.errors}, status_code=422)


async def plugin_not_found_handler(request: Request, exc: PluginNotFoundError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=404)


async def plugin_validation_handler(request: Request, exc: PluginValidationError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=422)


async def plugin_conflict_handler(request: Request, exc: PluginConflictError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=409)


def register_exception_handlers(app) -> None:
    app.add_exception_handler(ModelNotFoundException, model_not_found_handler)
    app.add_exception_handler(AgentQuestionConflictError, agent_question_conflict_handler)
    app.add_exception_handler(
        AgentQuestionInvalidAnswerError, agent_question_invalid_answer_handler
    )
    app.add_exception_handler(
        EngineeringManagerValidationError, engineering_manager_validation_handler
    )
    app.add_exception_handler(McpServerValidationError, mcp_server_validation_handler)
    app.add_exception_handler(McpServerConflictError, mcp_server_conflict_handler)
    app.add_exception_handler(WorkflowValidationError, workflow_validation_handler)
    app.add_exception_handler(WorkflowConflictError, workflow_conflict_handler)
    app.add_exception_handler(TerminalSettingsValidationError, terminal_settings_validation_handler)
    app.add_exception_handler(SettingsValidationError, settings_validation_handler)
    app.add_exception_handler(PluginNotFoundError, plugin_not_found_handler)
    app.add_exception_handler(PluginValidationError, plugin_validation_handler)
    app.add_exception_handler(PluginConflictError, plugin_conflict_handler)
