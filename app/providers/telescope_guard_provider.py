from fastapi_startkit.support import Provider
from fastapi_startkit_telescope import TelescopeProvider

from config.telescope import TelescopeConfig

TELESCOPE_PROVIDER = (TelescopeProvider, TelescopeConfig)


class TelescopeGuardProvider(Provider):
    provider_key = "telescope_guard"

    def boot(self) -> None:
        if not self.app.has("telescope"):
            return

        from app.middleware.telescope_local_only_middleware import TelescopeLocalOnlyMiddleware
        from app.services.telescope_redaction import install_redaction
        from app.services.telescope_rules import register_rejections

        register_rejections()
        install_redaction(self.app.make("telescope"))
        self.app.add_middleware(TelescopeLocalOnlyMiddleware, path=self.app.make("telescope").path)
