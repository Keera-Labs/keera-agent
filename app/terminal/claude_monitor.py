import asyncio
import re

from app.actions.agent_startup import wait_for_agent_cli
from app.actions.relay_delivery import deliver_pending_relay_messages
from app.models.Agent import Agent
from app.terminal.cli_supervisor import launch_cli
from app.terminal.readiness import mark_booting

_NO_CONV = re.compile(
    rb"No conversation found to continue|No previous sessions found for this project", re.IGNORECASE
)
_ANSI = re.compile(rb"\x1b\[[0-9;]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b[^[]")
MONITORED_TAIL_BYTES = 8192


def make_claude_session_monitor(
    agent_id,
    terminal,
    terminal_manager,
    session_id,
    build_cmd,
    after_restart=None,
    confirm_output=True,
):
    """
    Returns an on_output callback for WebsocketTerminal that:
      - Detects 'No conversation found to continue' and resets has_session=False (Part 1)
      - Schedules a restart via _restart() when the sentinel is detected
      - Sets has_session=True once non-trivial output is seen without the error (Part 3)

    after_restart: optional async callable invoked after Claude has been restarted
      (e.g. to re-inject the initial task message so the agent doesn't sit idle).
    """
    buf = bytearray()
    detected = False
    confirmed = False

    async def on_output(data: bytes) -> None:
        nonlocal detected, confirmed
        buf.extend(data)
        plain = _ANSI.sub(b"", bytes(buf))
        del buf[:-MONITORED_TAIL_BYTES]
        if not detected and _NO_CONV.search(plain):
            detected = True
            # Hold relay messages until the restarted CLI is up.
            ready_event = mark_booting(session_id)
            await Agent.where("id", agent_id).update({"has_session": False})
            asyncio.create_task(
                _restart(
                    agent_id,
                    terminal,
                    terminal_manager,
                    session_id,
                    build_cmd,
                    ready_event,
                    after_restart,
                )
            )
        if confirm_output and not detected and not confirmed and len(plain.strip()) > 20:
            confirmed = True
            await Agent.where("id", agent_id).update({"has_session": True})

    return on_output


async def _restart(
    agent_id, terminal, terminal_manager, session_id, build_cmd, ready_event, after_restart=None
):
    """Wait for the current process to exit, then restart Claude without --continue."""
    for _ in range(10):
        if not terminal.is_alive():
            break
        await asyncio.sleep(0.3)
    if not terminal_manager.find(session_id):
        return
    agent = await Agent.find(agent_id)
    if agent:
        await launch_cli(terminal, session_id, build_cmd(agent))
        await wait_for_agent_cli(terminal, agent_id)
        await Agent.where("id", agent_id).update({"has_session": True})
        if after_restart:
            await after_restart()
        ready_event.set()
        await deliver_pending_relay_messages(agent_id)
