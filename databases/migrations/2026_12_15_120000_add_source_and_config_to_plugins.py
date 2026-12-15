from fastapi_startkit.masoniteorm import Migration


class AddSourceAndConfigToPlugins(Migration):
    async def up(self):
        async with await self.schema.table("plugins") as table:
            table.string("source", 32).default("builtin")
            table.text("config").nullable()

    async def down(self):
        async with await self.schema.table("plugins") as table:
            table.drop_column("source")
            table.drop_column("config")
