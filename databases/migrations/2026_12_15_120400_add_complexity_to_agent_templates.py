from fastapi_startkit.masoniteorm import Migration


class AddComplexityToAgentTemplates(Migration):
    async def up(self):
        async with await self.schema.table("agent_templates") as table:
            table.string("complexity").default("auto")

    async def down(self):
        async with await self.schema.table("agent_templates") as table:
            table.drop_column("complexity")
