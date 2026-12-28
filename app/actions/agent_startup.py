import asyncio
import logging
import os

from fastapi_startkit.application import app

from app.actions.agent_status_action import broadcast_sidebar_agent_change
from app.actions.relay_delivery import deliver_pending_relay_messages
from app.models.Agent import Agent
from app.models.Project import Project
from app.terminal.connection_manager import ConnectionManager

logger = logging.getLogger("keera.agents")


async def wait_for_agent_cli(terminal, agent_id: int) -> bool:
    """Wait until the agent's freshly launched CLI can take its first message.

    A startup dialog is never answered for the user. If one is still open when
    the readiness wait gives up, the agent is flagged as blocked (log, dashboard
    activity and a UI event) and the wait continues until someone answers it, so
    the task is delivered then instead of being dropped.
    """
    if await terminal.wait_for_cli_ready():
        return True
    agent = await Agent.find(agent_id)
    previous_activity = agent.current_activity if agent else None
    await notify_startup_blocked(agent_id, terminal.startup_prompt)
    ready = await terminal.wait_for_cli_ready(min_wait=0, until_answered=True)
    await Agent.where("id", agent_id).update({"current_activity": previous_activity})
    return ready


async def notify_startup_blocked(agent_id: int, prompt: str | None) -> None:
    activity = f"Blocked on a startup dialog ({prompt}): open the agent's terminal to answer it"
    logger.warning("Agent %s: %s", agent_id, activity)
    await Agent.where("id", agent_id).update({"current_activity": activity})

    agent = await Agent.find(agent_id)
    if agent:
        await broadcast_sidebar_agent_change(agent)
    project = await Project.find(agent.project_id) if agent else None
    if project:
        await ConnectionManager.push_json(
            app().make("connections"),
            os.path.expanduser(project.path),
            {"type": "agent_startup_blocked", "agent_id": agent_id, "prompt": prompt},
        )


async def signal_ready_and_relay(event: asyncio.Event, agent_id: int, terminal) -> None:
    await wait_for_agent_cli(terminal, agent_id)
    event.set()
    await deliver_pending_relay_messages(agent_id)
