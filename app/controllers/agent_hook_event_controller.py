from functools import partial
from typing import Annotated

from fastapi import Header
from fastapi.responses import JSONResponse
from fastapi_startkit.application import app

from app.actions.agent_health_action import record_heartbeat
from app.actions.agent_question_action import has_pending_question, record_agent_questions
from app.actions.agent_status_action import (
    CLEARED_ATTENTION,
    hook_agent_id,
    live_agent,
    notify_agent_status,
    utc_now,
)
from app.domain.agents.queues.background_queue import hook_events
from app.models.Agent import Agent
from app.requests.agent_hook_event_request import AgentHookEventRequest
from app.terminal.terminal import Terminal


async def store(
    body: AgentHookEventRequest,
    x_keera_agent_id: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    """Receives Claude Code hooks that move an agent into or out of `needs_input`."""
    agent_id = hook_agent_id(x_keera_agent_id, body.cwd)
    if agent_id is not None:
        hook_events.dispatch(
            partial(_process, agent_id, body),
            key=agent_id,
            context=f"agent {agent_id} {body.hook_event_name}",
        )
    # Claude Code parses an HTTP hook's response as hook output, so it must stay empty.
    return JSONResponse({})


async def _process(agent_id: int, body: AgentHookEventRequest) -> None:
    agent = await live_agent(agent_id).first()
    if not agent:
        return
    await record_heartbeat(agent.id)
    await record_agent_questions(agent, body)
    if body.starts_turn() and agent.session_id:
        terminal = app().make("terminal").find(agent.session_id)
        if isinstance(terminal, Terminal) and terminal.is_alive():
            terminal.clear_user_typing()
    transition = await _apply(agent, body)
    if transition:
        status, attention_kind = transition
        await notify_agent_status(agent, status, attention_kind)


async def _apply(agent: Agent, event: AgentHookEventRequest) -> tuple[str, str | None] | None:
    """Persist the transition the event implies; the (status, attention_kind), or None if
    unchanged."""
    attention = event.attention()
    if attention and event.notifies_permission() and agent.attention_kind == "question":
        return None
    if attention:
        await live_agent(agent.id).update(
            {
                "status": "needs_input",
                "attention_kind": attention.kind,
                "attention_prompt": attention.prompt,
                "updated_at": utc_now(),
            }
        )
        return "needs_input", attention.kind

    # A tool call or a submitted prompt proves the agent is working, so any other status
    # (including a stale `waiting`) self-heals. PostToolUse fires on every tool call,
    # so an agent that is already running is not rewritten each time.
    if not event.resumes_work():
        return None
    if agent.status == "running" and event.hook_event_name == "PostToolUse":
        return None
    if event.finishes_tool_call() and await has_pending_question(agent.id):
        return None
    values = {"status": "running", **CLEARED_ATTENTION, "updated_at": utc_now()}
    if agent.provider == "gemini" and event.hook_event_name == "BeforeAgent":
        values["has_session"] = True
    await live_agent(agent.id).update(values)
    return ("running", None) if agent.status != "running" else None
