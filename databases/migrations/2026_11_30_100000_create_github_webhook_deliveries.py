from fastapi_startkit.masoniteorm import Migration


class CreateGithubWebhookDeliveries(Migration):
    async def up(self):
        async with await self.schema.create("github_webhook_deliveries") as table:
            table.increments("id")
            table.string("delivery_id").unique()
            table.timestamps()

    async def down(self):
        await self.schema.drop("github_webhook_deliveries")
