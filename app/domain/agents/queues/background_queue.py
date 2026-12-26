import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Hashable
from functools import partial

logger = logging.getLogger(__name__)


class BackgroundQueue:
    def __init__(
        self, name: str, slow_after: float | None = None, abandon_after: float | None = None
    ):
        self._name = name
        self._slow_after = slow_after
        self._abandon_after = abandon_after
        self._tails: dict[Hashable, asyncio.Task] = {}
        self._pending: set[asyncio.Task] = set()

    def dispatch(
        self, job: Callable[[], Awaitable[object]], *, context: str, key: Hashable | None = None
    ) -> None:
        previous = self._tails.get(key) if key is not None else None
        task = asyncio.create_task(self._run(job, context, previous, time.monotonic()))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)
        if key is not None:
            self._tails[key] = task
            task.add_done_callback(partial(self._release, key))

    async def drain(self) -> None:
        while self._pending:
            await asyncio.wait(set(self._pending))

    def is_idle(self) -> bool:
        return not self._pending

    def _release(self, key: Hashable, task: asyncio.Task) -> None:
        if self._tails.get(key) is task:
            del self._tails[key]

    async def _run(
        self,
        job: Callable[[], Awaitable[object]],
        context: str,
        previous: asyncio.Task | None,
        queued_at: float,
    ) -> None:
        if previous:
            await asyncio.wait([previous])
        started_at = time.monotonic()
        try:
            async with asyncio.timeout(self._abandon_after):
                await job()
        except Exception:
            logger.exception(
                "Failed %s %s after %.2fs", self._name, context, time.monotonic() - started_at
            )
        finally:
            self._report_if_slow(context, started_at - queued_at, time.monotonic() - started_at)

    def _report_if_slow(self, context: str, queued: float, ran: float) -> None:
        if self._slow_after is None or queued + ran <= self._slow_after:
            return
        logger.warning("Slow %s %s: queued %.2fs, ran %.2fs", self._name, context, queued, ran)


hook_events = BackgroundQueue("hook event", slow_after=1.0, abandon_after=20.0)
relay_deliveries = BackgroundQueue("relay delivery")
websocket_pushes = BackgroundQueue("websocket push", slow_after=1.0, abandon_after=10.0)


async def drain() -> None:
    queues = (hook_events, relay_deliveries, websocket_pushes)
    while not all(queue.is_idle() for queue in queues):
        for queue in queues:
            await queue.drain()
