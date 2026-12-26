import datetime
import json
import os
import re
from functools import partial

from fastapi_startkit.application import app

from app.domain.agents.queues.background_queue import websocket_pushes
from app.events.sidebar_events import SidebarScope, broadcast_sidebar_changed
from app.models.Agent import Agent
from app.models.Project import Project
from app.terminal.connection_manager import ConnectionManager

# `claude --worktree agent-<id>` runs the agent in <project>/.claude/worktrees/agent-<id>.
_WORKTREE_AGENT = re.compile(r"/\.claude/worktrees/agent-(\d+)(?:/|$)")

CLEARED_ATTENTION = {"attention_kind": None, "attention_prompt": None}


def hook_agent_id(header: str | None, cwd: str | None = None) -> int | None:
    """The agent a hook came from: the agent-id header, else an agent worktree cwd.

    The header is empty (or the literal `$KEERA_AGENT_ID`) when the hook fires in a
    terminal keera did not spawn for an agent, so anything non-numeric is ignored.
    """
    if header and header.strip().isdigit():
        return int(header.strip())
    match = _WORKTREE_AGENT.search(cwd or "")
    return int(match.group(1)) if match else None


def live_agent(agent_id: int):
    return Agent.where("id", agent_id).where_null("deleted_at")


async def find_hook_agent(header: str | None, cwd: str | None = None) -> Agent | None:
    agent_id = hook_agent_id(header, cwd)
    if agent_id is None:
        return None
    return await live_agent(agent_id).first()


async def broadcast_sidebar_agent_change(agent: Agent) -> None:
    scope = SidebarScope.ENGINEERING_MANAGER if agent.project_id is None else SidebarScope.AGENTS
    await broadcast_sidebar_changed(scope, agent.project_id)


def utc_now() -> str:
    # Builder updates skip the timestamp observer; the sidebar reads updated_at as the
    # agent's last activity.
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S")


def push_to_bridge(bridge, payload: str) -> None:
    websocket_pushes.dispatch(partial(bridge.write, payload), key=id(bridge), context="to a bridge")


async def notify_agent_status(agent: Agent, status: str, attention_kind: str | None = None) -> None:
    await broadcast_sidebar_agent_change(agent)
    conn_manager: ConnectionManager = app().make("connections")
    payload = json.dumps(
        {
            "type": "agent_status",
            "agent_id": agent.id,
            "status": status,
            "attention_kind": attention_kind,
        }
    )
    if agent.project_id is None:
        bridges = []
        session_id = getattr(agent, "session_id", None)
        if session_id:
            bridge = conn_manager.get(session_id)
            if bridge:
                bridges.append(bridge)
        working_dir = getattr(agent, "working_directory", None)
        if working_dir:
            for bridge in conn_manager.all_for_cwd(os.path.expanduser(working_dir)):
                if bridge not in bridges:
                    bridges.append(bridge)
        for bridge in bridges:
            push_to_bridge(bridge, payload)
        return

    project = await Project.find(agent.project_id)
    if not project:
        return
    for bridge in conn_manager.all_for_cwd(os.path.expanduser(project.path)):
        push_to_bridge(bridge, payload)
