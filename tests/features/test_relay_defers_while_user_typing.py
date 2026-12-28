import asyncio
import os
import stat
import sys
import tempfile
import uuid

from fastapi_startkit.application import app
from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.actions.agent_message_send_action import AgentMessageSendAction
from app.actions.claude_hook_action import AGENT_ID_ENV
from app.actions.relay_delivery import deliver_pending_relay_messages
from app.controllers.claude_hook_controller import _deliver_agent_relay_messages
from app.domain.agents.queues import background_queue
from app.models.AgentRelayMessage import AgentRelayMessage
from app.terminal.manager import TerminalManager
from app.terminal.readiness import claude_ready, mark_booting
from app.terminal.terminal import PASTE_END, PASTE_START
from app.terminal.websocket_terminal import WebsocketTerminal
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase

FAKE_CLI = f"""#!{sys.executable}
import os, termios, tty
tty.setraw(0, termios.TCSADRAIN)
os.write(1, b"ready\\r\\n")
with open(os.environ["FAKE_CLI_LOG"], "ab", buffering=0) as log:
    while True:
        chunk = os.read(0, 65536)
        if not chunk:
            break
        log.write(len(chunk).to_bytes(4, "big") + chunk)
        os.write(1, b"echo " + str(len(chunk)).encode() + b"\\r\\n")
"""


def _read_stream(path: str) -> bytes:
    if not os.path.exists(path):
        return b""
    data = open(path, "rb").read()
    parts, i = [], 0
    while i + 4 <= len(data):
        size = int.from_bytes(data[i : i + 4], "big")
        parts.append(data[i + 4 : i + 4 + size])
        i += 4 + size
    return b"".join(parts)


async def _wait_until(predicate, timeout: float = 5.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("Condition not met before timeout")


class FakeWebSocket:
    def __init__(self) -> None:
        self.inbox: asyncio.Queue = asyncio.Queue()

    async def receive(self) -> dict:
        return await self.inbox.get()

    async def send_bytes(self, data: bytes) -> None:
        pass

    async def send_text(self, data: str) -> None:
        pass

    def push_text(self, text: str) -> None:
        self.inbox.put_nowait({"type": "websocket.receive", "text": text})

    def push_disconnect(self) -> None:
        self.inbox.put_nowait({"type": "websocket.disconnect"})


class TestRelayDefersWhileUserTyping(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.dir = tempfile.mkdtemp()
        self.log = os.path.join(self.dir, "stdin.log")
        self.script = os.path.join(self.dir, "fake_cli")
        with open(self.script, "w") as f:
            f.write(FAKE_CLI)
        os.chmod(self.script, os.stat(self.script).st_mode | stat.S_IEXEC)

        self.session_id = str(uuid.uuid4())
        self.project = await ProjectFactory.new().create(path=self.dir)
        self.sender = await AgentFactory.new().create(project_id=self.project.id, name="Engineer")
        self.receiver = await AgentFactory.new().create(
            project_id=self.project.id, name="PM", session_id=self.session_id
        )

        self.manager: TerminalManager = app().make("terminal")
        env = dict(os.environ, FAKE_CLI_LOG=self.log, **{AGENT_ID_ENV: str(self.receiver.id)})
        self.manager.create(shell=self.script, cwd=self.dir, env=env, session_id=self.session_id)
        self.terminal = self.manager.get(self.session_id)
        self.terminal.user_input_settle = 0.05
        self.terminal.echo_settle = 0.05
        self.terminal.set_on_user_input_idle(self._flush_receiver)

        self.ws = FakeWebSocket()
        bridge = WebsocketTerminal(self.ws, self.terminal)
        self.reader = asyncio.create_task(bridge.run(stop_on_disconnect=False))
        await self.terminal.wait_for_cli_ready(min_wait=0.1, quiet=0.1, timeout=2.0)
        mark_booting(self.session_id).set()

    async def _flush_receiver(self) -> None:
        await deliver_pending_relay_messages(self.receiver.id)

    async def asyncTearDown(self):
        self.reader.cancel()
        await self.manager.close(self.session_id)
        claude_ready.pop(self.session_id, None)
        await super().asyncTearDown()

    async def test_incoming_message_defers_while_user_types_then_flushes_after_enter(self):
        self.ws.push_text("fix the auth")
        await _wait_until(lambda: b"fix the auth" in _read_stream(self.log))
        self.assertTrue(self.terminal.user_is_typing)

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "PR #42 is ready"
        ).execute()

        self.assertFalse(delivered)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "pending")
        self.assertEqual(_read_stream(self.log), b"fix the auth")

        self.ws.push_text(" bug\r")

        expected_relay = (
            PASTE_START + b"[Message from Agent 'Engineer']: PR #42 is ready" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))

        stream = _read_stream(self.log)
        self.assertEqual(stream, b"fix the auth bug\r" + expected_relay)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_stop_hook_does_not_inject_while_user_is_typing(self):
        self.ws.push_text("draft message")
        await _wait_until(lambda: b"draft message" in _read_stream(self.log))

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "status update"
        ).execute()
        self.assertFalse(delivered)

        await _deliver_agent_relay_messages(self.project, self.dir)

        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "pending")
        self.assertEqual(_read_stream(self.log), b"draft message")

    async def test_backspace_to_empty_flushes_queued_messages(self):
        self.ws.push_text("oops")
        await _wait_until(lambda: b"oops" in _read_stream(self.log))

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "after backspace"
        ).execute()
        self.assertFalse(delivered)

        self.ws.push_text("\x7f\x7f\x7f\x7f")

        expected_relay = (
            PASTE_START + b"[Message from Agent 'Engineer']: after backspace" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_ctrl_c_and_ctrl_u_flush_queued_messages(self):
        for cancel_key, content in (("\x03", "after ctrl c"), ("\x15", "after ctrl u")):
            with self.subTest(cancel_key=cancel_key):
                self.ws.push_text("nevermind")
                await _wait_until(lambda: self.terminal.user_is_typing)

                msg_id, delivered = await AgentMessageSendAction.prepare(
                    self.sender, self.receiver, content
                ).execute()
                self.assertFalse(delivered)

                self.ws.push_text(cancel_key)

                expected = (
                    PASTE_START
                    + f"[Message from Agent 'Engineer']: {content}".encode()
                    + PASTE_END
                    + b"\r"
                )
                await _wait_until(lambda: expected in _read_stream(self.log))
                self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_multiline_newline_does_not_flush_prematurely(self):
        self.ws.push_text("line one")
        self.ws.push_text("\n")
        self.ws.push_text("\x1b\r")
        await _wait_until(lambda: b"line one\n\x1b\r" in _read_stream(self.log))

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "wait for submit"
        ).execute()
        self.assertFalse(delivered)
        await asyncio.sleep(0.15)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "pending")
        self.assertNotIn(b"wait for submit", _read_stream(self.log))

        self.ws.push_text("line two\r")
        expected_relay = (
            PASTE_START + b"[Message from Agent 'Engineer']: wait for submit" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_multiple_queued_messages_deliver_in_order(self):
        self.ws.push_text("my prompt")
        await _wait_until(lambda: b"my prompt" in _read_stream(self.log))

        id_1, d_1 = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "first update"
        ).execute()
        id_2, d_2 = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "second update"
        ).execute()
        self.assertFalse(d_1)
        self.assertFalse(d_2)

        self.ws.push_text("\r")

        relay_1 = PASTE_START + b"[Message from Agent 'Engineer']: first update" + PASTE_END + b"\r"
        relay_2 = (
            PASTE_START + b"[Message from Agent 'Engineer']: second update" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: relay_2 in _read_stream(self.log))

        stream = _read_stream(self.log)
        self.assertEqual(stream, b"my prompt\r" + relay_1 + relay_2)
        self.assertEqual((await AgentRelayMessage.find(id_1)).status, "delivered")
        self.assertEqual((await AgentRelayMessage.find(id_2)).status, "delivered")

    async def test_resuming_typing_during_settle_keeps_message_deferred(self):
        self.terminal.user_input_settle = 0.25
        self.ws.push_text("first")
        await _wait_until(lambda: b"first" in _read_stream(self.log))

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "deferred twice"
        ).execute()
        self.assertFalse(delivered)

        self.ws.push_text("\r")
        await asyncio.sleep(0.05)
        self.ws.push_text("second")
        await asyncio.sleep(0.3)

        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "pending")
        self.assertNotIn(b"deferred twice", _read_stream(self.log))

        self.ws.push_text("\r")
        expected_relay = (
            PASTE_START + b"[Message from Agent 'Engineer']: deferred twice" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_idle_terminal_delivers_immediately_even_after_focus_and_mouse_events(self):
        self.ws.push_text("\x1b[I")
        self.ws.push_text("\x1b[<64;10;20M")
        self.ws.push_text("\x1b[O")
        await asyncio.sleep(0.05)
        self.assertFalse(self.terminal.user_is_typing)

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "immediate hello"
        ).execute()

        self.assertTrue(delivered)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")
        expected_relay = (
            PASTE_START + b"[Message from Agent 'Engineer']: immediate hello" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))

    async def test_user_typing_during_inflight_send_does_not_interleave_before_submit(self):
        self.terminal.echo_settle = 0.2

        send_task = asyncio.create_task(self.terminal.send_if_idle("inflight message"))
        await _wait_until(lambda: b"inflight message" in _read_stream(self.log))

        self.ws.push_text("user start")

        sent = await send_task
        self.assertTrue(sent)
        expected = PASTE_START + b"inflight message" + PASTE_END + b"\ruser start"
        await _wait_until(lambda: expected == _read_stream(self.log))
        self.assertTrue(self.terminal.user_is_typing)

    async def test_typing_mid_idle_flush_does_not_cancel_inflight_paste_submit(self):
        self.terminal.user_input_settle = 0.05
        self.terminal.echo_settle = 0.25

        self.ws.push_text("draft")
        await _wait_until(lambda: b"draft" in _read_stream(self.log))

        id_1, d_1 = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "first flushed"
        ).execute()
        id_2, d_2 = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "second queued"
        ).execute()
        self.assertFalse(d_1)
        self.assertFalse(d_2)

        self.ws.push_text("\r")
        await _wait_until(lambda: b"first flushed" in _read_stream(self.log))

        self.ws.push_text("new input")
        await _wait_until(lambda: b"new input" in _read_stream(self.log))

        relay_1 = (
            PASTE_START + b"[Message from Agent 'Engineer']: first flushed" + PASTE_END + b"\r"
        )
        self.assertEqual(_read_stream(self.log), b"draft\r" + relay_1 + b"new input")
        self.assertEqual((await AgentRelayMessage.find(id_1)).status, "delivered")
        self.assertEqual((await AgentRelayMessage.find(id_2)).status, "pending")
        self.assertTrue(self.terminal.user_is_typing)

        self.ws.push_text("\r")
        relay_2 = (
            PASTE_START + b"[Message from Agent 'Engineer']: second queued" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: relay_2 in _read_stream(self.log))
        self.assertEqual(
            _read_stream(self.log),
            b"draft\r" + relay_1 + b"new input\r" + relay_2,
        )
        self.assertEqual((await AgentRelayMessage.find(id_2)).status, "delivered")

    async def test_message_arriving_during_settle_stays_queued_in_fifo_order(self):
        self.terminal.user_input_settle = 0.25

        self.ws.push_text("draft")
        await _wait_until(lambda: b"draft" in _read_stream(self.log))

        id_1, d_1 = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "older message"
        ).execute()
        self.assertFalse(d_1)

        self.ws.push_text("\r")
        await _wait_until(lambda: self.terminal.user_input_settling)
        self.assertFalse(self.terminal.user_is_typing)
        self.assertTrue(self.terminal.user_input_busy)

        id_2, d_2 = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "newer during settle"
        ).execute()
        self.assertFalse(d_2)
        self.assertEqual((await AgentRelayMessage.find(id_1)).status, "pending")
        self.assertEqual((await AgentRelayMessage.find(id_2)).status, "pending")

        relay_1 = (
            PASTE_START + b"[Message from Agent 'Engineer']: older message" + PASTE_END + b"\r"
        )
        relay_2 = (
            PASTE_START
            + b"[Message from Agent 'Engineer']: newer during settle"
            + PASTE_END
            + b"\r"
        )
        await _wait_until(lambda: relay_2 in _read_stream(self.log))

        self.assertEqual(_read_stream(self.log), b"draft\r" + relay_1 + relay_2)
        self.assertEqual((await AgentRelayMessage.find(id_1)).status, "delivered")
        self.assertEqual((await AgentRelayMessage.find(id_2)).status, "delivered")

    async def test_single_key_tui_prompt_flushes_after_stale_timeout(self):
        self.terminal.user_input_stale_timeout = 0.15

        self.ws.push_text("1")
        await _wait_until(lambda: b"1" in _read_stream(self.log))
        self.assertTrue(self.terminal.user_is_typing)

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "after stale timeout"
        ).execute()
        self.assertFalse(delivered)

        expected_relay = (
            PASTE_START
            + b"[Message from Agent 'Engineer']: after stale timeout"
            + PASTE_END
            + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertFalse(self.terminal.user_is_typing)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_ws_disconnect_mid_paste_clears_paste_lock_and_flushes(self):
        self.ws.push_text("\x1b[200~")
        await _wait_until(lambda: self.terminal.user_is_typing)

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "after ws disconnect"
        ).execute()
        self.assertFalse(delivered)

        self.ws.push_disconnect()

        expected_relay = (
            PASTE_START
            + b"[Message from Agent 'Engineer']: after ws disconnect"
            + PASTE_END
            + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertFalse(self.terminal.user_is_typing)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_user_prompt_submit_hook_clears_stuck_typing_and_flushes(self):
        self.ws.push_text("y")
        await _wait_until(lambda: b"y" in _read_stream(self.log))
        self.assertTrue(self.terminal.user_is_typing)

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "after prompt hook"
        ).execute()
        self.assertFalse(delivered)

        response = await self.post(
            "/api/agent-hook-events",
            json={"hook_event_name": "UserPromptSubmit", "cwd": self.dir},
            headers={"X-Keera-Agent-Id": str(self.receiver.id)},
        )
        await background_queue.drain()
        self.assertEqual(response.status_code, 200)

        expected_relay = (
            PASTE_START + b"[Message from Agent 'Engineer']: after prompt hook" + PASTE_END + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertFalse(self.terminal.user_is_typing)
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")

    async def test_idle_flush_exception_is_logged_and_recovers(self):
        attempts = 0

        async def flaky_flush() -> None:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("transient failure")
            await self._flush_receiver()

        self.terminal.set_on_user_input_idle(flaky_flush)
        self.ws.push_text("first")
        await _wait_until(lambda: self.terminal.user_is_typing)

        msg_id, delivered = await AgentMessageSendAction.prepare(
            self.sender, self.receiver, "recover after error"
        ).execute()
        self.assertFalse(delivered)

        with self.assertLogs("app.terminal.terminal", level="ERROR") as logs:
            self.ws.push_text("\r")
            await _wait_until(lambda: attempts == 1)
            await asyncio.sleep(0.05)

        self.assertTrue(any("Idle user input flush failed" in line for line in logs.output))
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "pending")

        self.ws.push_text("retry")
        await _wait_until(lambda: self.terminal.user_is_typing)
        self.ws.push_text("\r")
        expected_relay = (
            PASTE_START
            + b"[Message from Agent 'Engineer']: recover after error"
            + PASTE_END
            + b"\r"
        )
        await _wait_until(lambda: expected_relay in _read_stream(self.log))
        self.assertEqual((await AgentRelayMessage.find(msg_id)).status, "delivered")
