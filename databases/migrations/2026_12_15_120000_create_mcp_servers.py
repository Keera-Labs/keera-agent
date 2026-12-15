from fastapi_startkit.masoniteorm import Migration


class CreateMcpServers(Migration):
    async def up(self):
        async with await self.schema.create("mcp_servers") as table:
            table.increments("id")
            table.integer("project_id").nullable().index()
            table.string("name")
            table.string("transport").default("stdio")
            table.string("command").nullable()
            table.text("args").nullable()
            table.string("url").nullable()
            table.text("env").nullable()
            table.boolean("enabled").default(True)
            table.text("providers").nullable()
            table.string("source").default("user")
            table.timestamps()

    async def down(self):
        await self.schema.drop("mcp_servers")
