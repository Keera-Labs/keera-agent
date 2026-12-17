from collections.abc import Awaitable, Callable

from fastapi_startkit.container import Container
from fastapi_startkit.masoniteorm.migrations import Migration
from fastapi_startkit.masoniteorm.schema import Schema
from fastapi_startkit_telescope.config.protocol import DatabaseTablesConfigProtocol
from fastapi_startkit_telescope.config.telescope import DatabaseTablesConfig


def _configured_tables() -> DatabaseTablesConfigProtocol:
    try:
        container = Container.instance()
    except RuntimeError:
        container = None
    if container is not None and container.has("telescope.config"):
        return container.make("telescope.config").storage.database.tables
    return DatabaseTablesConfig()


class CreateTelescopeTables(Migration):
    def __init__(
        self,
        connection: str,
        schema: Schema,
        tables: DatabaseTablesConfigProtocol | None = None,
    ):
        super().__init__(connection, schema.on(connection))
        resolved_tables = tables if tables is not None else _configured_tables()
        if not isinstance(resolved_tables, DatabaseTablesConfigProtocol):
            raise TypeError(
                f"Unsupported Telescope tables config {type(resolved_tables).__name__!r}"
            )
        self.tables = resolved_tables

    async def up(self) -> None:
        for name, build in (
            (self.tables.entries, self.create_entries),
            (self.tables.tags, self.create_tags),
            (self.tables.monitoring, self.create_monitoring),
        ):
            await self.ensure(name, build)

    async def down(self) -> None:
        for name in (self.tables.tags, self.tables.entries, self.tables.monitoring):
            await self.schema.drop_table_if_exists(name)

    async def ensure(self, name: str, build: Callable[[], Awaitable[None]]) -> None:
        if await self.schema.has_table(name):
            return
        try:
            await build()
        except Exception as error:
            if "already exists" not in str(error).lower() and not await self.schema.has_table(name):
                raise

    async def create_entries(self) -> None:
        async with await self.schema.create(self.tables.entries) as table:
            table.big_increments("sequence")
            table.uuid("uuid")
            table.uuid("batch_id")
            table.string("family_hash", 255, nullable=True)
            table.boolean("should_display_on_index").default(True)
            table.string("type", 20)
            table.long_text("content")
            table.datetime("created_at", nullable=True)
            table.datetime("updated_at", nullable=True)
            table.unique("uuid")
            table.index("batch_id")
            table.index("family_hash")
            table.index("created_at")
            table.index(["type", "should_display_on_index"])

    async def create_tags(self) -> None:
        async with await self.schema.create(self.tables.tags) as table:
            table.uuid("entry_uuid")
            table.string("tag", 255)
            table.index("tag")
            table.primary(["entry_uuid", "tag"])
            table.foreign("entry_uuid").references("uuid").on(self.tables.entries).on_delete(
                "cascade"
            )

    async def create_monitoring(self) -> None:
        async with await self.schema.create(self.tables.monitoring) as table:
            table.string("tag", 255)
            table.primary("tag")
