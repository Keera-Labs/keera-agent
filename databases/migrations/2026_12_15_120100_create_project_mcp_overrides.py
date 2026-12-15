from fastapi_startkit.masoniteorm import Migration


class CreateProjectMcpOverrides(Migration):
    async def up(self):
        async with await self.schema.create("project_mcp_overrides") as table:
            table.increments("id")
            table.integer("project_id").index()
            table.integer("mcp_server_id").index()
            table.boolean("enabled").default(True)
            table.timestamps()
            table.unique(["project_id", "mcp_server_id"])

    async def down(self):
        await self.schema.drop("project_mcp_overrides")
