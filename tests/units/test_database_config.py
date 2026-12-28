import asyncio
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine

from config.database import DatabaseConfig

CONCURRENT_WRITES = 200


class TestDatabaseConfig(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        options = DatabaseConfig().connections["sqlite"].engine_options()
        self.engine = create_async_engine(
            f"sqlite+aiosqlite:///{Path(directory.name) / 'keera.db'}", **options
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.execute(text("CREATE TABLE entries (id INTEGER PRIMARY KEY)"))

    async def _insert(self, delay: float) -> None:
        await asyncio.sleep(delay)
        async with self.engine.begin() as connection:
            await connection.execute(text("INSERT INTO entries DEFAULT VALUES"))

    async def _fail(self, delay: float) -> None:
        await asyncio.sleep(delay)
        with self.assertRaises(OperationalError):
            async with self.engine.begin() as connection:
                await connection.execute(text("SELECT * FROM missing"))

    async def _count(self) -> int:
        async with self.engine.connect() as connection:
            return (await connection.execute(text("SELECT COUNT(*) FROM entries"))).scalar_one()

    async def test_a_rollback_never_discards_another_tasks_confirmed_write(self):
        delays = [index / 1000 for index in range(CONCURRENT_WRITES)]

        await asyncio.gather(
            *(self._insert(delay) for delay in delays), *(self._fail(delay) for delay in delays)
        )

        self.assertEqual(await self._count(), CONCURRENT_WRITES)

    async def test_an_open_transaction_is_isolated_from_other_tasks(self):
        async with self.engine.connect() as uncommitted:
            await uncommitted.execute(text("INSERT INTO entries DEFAULT VALUES"))

            self.assertEqual(await self._count(), 0)

    async def test_readers_do_not_block_writers(self):
        async with self.engine.connect() as reader:
            await reader.execute(text("BEGIN"))
            await reader.execute(text("SELECT COUNT(*) FROM entries"))

            await asyncio.wait_for(self._insert(0), timeout=2)

        self.assertEqual(await self._count(), 1)
