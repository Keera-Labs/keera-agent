from app.controllers.global_settings_controller import write_global_setting
from app.domain.settings.services.global_settings_service import read_typed_global_setting
from app.requests.appearance_settings_request import AppearanceSettingsRequest
from app.resources.appearance_settings_resource import AppearanceSettingsResource

SETTINGS_KEY = "appearance"
DEFAULTS = AppearanceSettingsRequest(ui_font_size=13)


async def current() -> AppearanceSettingsRequest:
    return await read_typed_global_setting(SETTINGS_KEY, AppearanceSettingsRequest) or DEFAULTS


async def show() -> AppearanceSettingsResource:
    return AppearanceSettingsResource((await current()).model_dump())


async def update(body: AppearanceSettingsRequest) -> AppearanceSettingsResource:
    await write_global_setting(SETTINGS_KEY, body.model_dump())
    return AppearanceSettingsResource(body.model_dump())
