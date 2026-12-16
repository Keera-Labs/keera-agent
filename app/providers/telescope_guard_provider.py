from fastapi_startkit.support import Provider


class TelescopeGuardProvider(Provider):
    provider_key = "telescope_guard"

    def boot(self) -> None:
        if not self.app.has("telescope"):
            return

        from app.middleware.telescope_local_only_middleware import TelescopeLocalOnlyMiddleware
        from app.services.telescope_rules import register_rejections

        register_rejections()
        self.app.add_middleware(TelescopeLocalOnlyMiddleware, path=self.app.make("telescope").path)
