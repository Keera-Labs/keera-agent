from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOOPBACK_CLIENTS = frozenset({"127.0.0.1", "::1", "localhost"})


class TelescopeLocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, path: str):
        self.app = app
        self.path = path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self._is_telescope(scope) and not self._is_loopback(scope):
            await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _is_telescope(self, scope: Scope) -> bool:
        return scope["path"] == self.path or scope["path"].startswith(self.path + "/")

    @staticmethod
    def _is_loopback(scope: Scope) -> bool:
        client = scope.get("client")
        return client is not None and client[0] in LOOPBACK_CLIENTS
