import asyncio
import uuid
from unittest.mock import AsyncMock, Mock, patch

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.models.Agent import Agent
from app.terminal import claude_monitor
from app.terminal.claude_monitor import MONITORED_TAIL_BYTES, make_claude_session_monitor
from app.terminal.readiness import claude_ready
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase

NO_CONVERSATION = b"\x1b[31mNo conversation \x1b[1mfound to continue\x1b[0m\r\n"
SPINNER_FRAME = b"\x1b[2K\x1b[38;2;215;119;87m*\x1b[39m Working (12s)\r\n"
PTY_CHUNK = (SPINNER_FRAME * 200)[:4096]


class ScanSizeRecorder:
    def __init__(self, pattern):
        self.pattern = pattern
        self.sizes = []

    def sub(self, replacement, output):
        self.sizes.append(len(output))
        return self.pattern.sub(replacement, output)


class TestClaudeSessionMonitor(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        project = await ProjectFactory.new().create()
        self.agent = await AgentFactory.new().create(project_id=project.id, has_session=True)
        self.session_id = str(uuid.uuid4())
        self.addCleanup(claude_ready.pop, self.session_id, None)
        self.restarted = asyncio.Event()
        self.launch_cli = self._patch("launch_cli")
        self._patch("wait_for_agent_cli")
        self._patch("deliver_pending_relay_messages")

    def _patch(self, name):
        patcher = patch.object(claude_monitor, name, AsyncMock())
        self.addCleanup(patcher.stop)
        return patcher.start()

    def _monitor(self, confirm_output=True):
        async def after_restart():
            self.restarted.set()

        return make_claude_session_monitor(
            self.agent.id,
            Mock(is_alive=Mock(return_value=False)),
            Mock(),
            self.session_id,
            lambda agent: "claude",
            after_restart=after_restart,
            confirm_output=confirm_output,
        )

    async def _has_session(self):
        return bool((await Agent.find(self.agent.id)).has_session)

    async def _assert_restarted_once(self):
        await asyncio.wait_for(self.restarted.wait(), 5)
        self.launch_cli.assert_awaited_once()
        self.assertTrue(await self._has_session())

    async def test_missing_conversation_clears_has_session_then_restarts(self):
        relaunch_allowed = asyncio.Event()

        async def launch_when_allowed(*_):
            await relaunch_allowed.wait()

        self.launch_cli.side_effect = launch_when_allowed

        await self._monitor()(NO_CONVERSATION)

        self.assertFalse(await self._has_session())
        relaunch_allowed.set()
        await self._assert_restarted_once()

    async def test_missing_conversation_is_detected_at_every_split_point(self):
        for split in range(1, len(NO_CONVERSATION)):
            with self.subTest(split=split):
                self.restarted.clear()
                self.launch_cli.reset_mock()
                on_output = self._monitor(confirm_output=False)
                await on_output(NO_CONVERSATION[:split])
                await on_output(NO_CONVERSATION[split:])
                await self._assert_restarted_once()

    async def test_split_missing_conversation_is_detected_after_long_output(self):
        on_output = self._monitor(confirm_output=False)
        for _ in range(20):
            await on_output(PTY_CHUNK)

        for byte in NO_CONVERSATION:
            await on_output(bytes([byte]))

        await self._assert_restarted_once()

    async def test_missing_conversation_at_the_start_of_a_large_chunk_is_detected(self):
        on_output = self._monitor(confirm_output=False)

        await on_output(NO_CONVERSATION + PTY_CHUNK * 10)

        await self._assert_restarted_once()

    async def test_output_split_across_chunks_confirms_the_session(self):
        await Agent.where("id", self.agent.id).update({"has_session": False})
        on_output = self._monitor()

        await on_output(b"\x1b[1mWelcome")
        self.assertFalse(await self._has_session())
        await on_output(b" back, ready to work\x1b[0m")

        self.assertTrue(await self._has_session())
        self.launch_cli.assert_not_awaited()

    async def test_scanned_output_stays_bounded_over_a_long_session(self):
        recorder = ScanSizeRecorder(claude_monitor._ANSI)
        with patch.object(claude_monitor, "_ANSI", recorder):
            on_output = self._monitor()
            for _ in range(500):
                await on_output(PTY_CHUNK)

        self.assertEqual(500, len(recorder.sizes))
        self.assertLessEqual(max(recorder.sizes), MONITORED_TAIL_BYTES + len(PTY_CHUNK))
