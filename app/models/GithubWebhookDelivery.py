from fastapi_startkit.masoniteorm import Model


class GithubWebhookDelivery(Model):
    __table__ = "github_webhook_deliveries"

    delivery_id: str
