from fastapi_startkit.application import app

from app.terminal.readiness import claude_ready


async def stop_agent_session(session_id: str | None) -> None:
    if not session_id:
        return

    conn_manager = app().make("connections")
    bridge = conn_manager.get(session_id)
    conn_manager.remove(session_id)
    if bridge and bridge.websocket is not None:
        try:
            await bridge.websocket.close()
        except Exception:
            pass

    claude_ready.pop(session_id, None)
    await app().make("terminal").close(session_id)


class TerminalSessionStopper:
    async def stop(self, session_id: str | None) -> None:
        await stop_agent_session(session_id)
