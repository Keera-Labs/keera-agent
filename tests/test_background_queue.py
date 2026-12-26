import asyncio
import unittest

from app.domain.agents.queues.background_queue import BackgroundQueue

LOGGER = "app.domain.agents.queues.background_queue"


class TestBackgroundQueue(unittest.IsolatedAsyncioTestCase):
    async def test_jobs_with_the_same_key_run_in_dispatch_order(self):
        queue = BackgroundQueue("test")
        ran = []

        async def job(name: str, delay: float):
            await asyncio.sleep(delay)
            ran.append(name)

        queue.dispatch(lambda: job("first", 0.05), context="first", key=1)
        queue.dispatch(lambda: job("second", 0), context="second", key=1)
        await queue.drain()

        self.assertEqual(ran, ["first", "second"])

    async def test_a_blocked_key_does_not_hold_back_other_keys(self):
        queue = BackgroundQueue("test")
        release = asyncio.Event()
        ran = asyncio.Event()

        async def job():
            ran.set()

        queue.dispatch(release.wait, context="blocked", key=1)
        queue.dispatch(job, context="other", key=2)
        await asyncio.wait_for(ran.wait(), 1)

        release.set()
        await queue.drain()

    async def test_a_failed_job_is_logged_and_the_next_one_still_runs(self):
        queue = BackgroundQueue("test")
        ran = []

        async def fail():
            raise RuntimeError("boom")

        async def job():
            ran.append(True)

        with self.assertLogs(LOGGER, "ERROR") as logs:
            queue.dispatch(fail, context="agent 7 Stop", key=7)
            queue.dispatch(job, context="next", key=7)
            await queue.drain()

        self.assertIn("agent 7 Stop", logs.output[0])
        self.assertIn("RuntimeError: boom", logs.output[0])
        self.assertEqual(ran, [True])

    async def test_a_slow_job_is_logged_with_its_timings(self):
        queue = BackgroundQueue("test", slow_after=0.01)

        with self.assertLogs(LOGGER, "WARNING") as logs:
            queue.dispatch(lambda: asyncio.sleep(0.03), context="agent 7 Stop", key=7)
            await queue.drain()

        self.assertRegex(logs.output[0], r"Slow test agent 7 Stop: queued [\d.]+s, ran [\d.]+s")

    async def test_a_stuck_job_is_abandoned_and_logs_where_it_hung(self):
        queue = BackgroundQueue("test", abandon_after=0.02)
        ran = []

        async def stuck_on_the_database():
            await asyncio.Event().wait()

        async def job():
            ran.append(True)

        with self.assertLogs(LOGGER, "ERROR") as logs:
            queue.dispatch(stuck_on_the_database, context="stuck", key=1)
            queue.dispatch(job, context="next", key=1)
            await queue.drain()

        self.assertIn("stuck_on_the_database", logs.output[0])
        self.assertEqual(ran, [True])
