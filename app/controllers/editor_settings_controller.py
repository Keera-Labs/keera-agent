from app.controllers.global_settings_controller import write_global_setting
from app.domain.settings.services.global_settings_service import read_typed_global_setting
from app.requests.editor_settings_request import EditorSettingsRequest
from app.resources.editor_settings_resource import EditorSettingsResource

SETTINGS_KEY = "editor"
DEFAULTS = EditorSettingsRequest(font_family="dank-mono", font_size=13)


async def _saved() -> EditorSettingsRequest | None:
    return await read_typed_global_setting(SETTINGS_KEY, EditorSettingsRequest)


async def current() -> EditorSettingsRequest:
    return await _saved() or DEFAULTS


async def show() -> EditorSettingsResource:
    saved = await _saved()
    return EditorSettingsResource(
        {**(saved or DEFAULTS).model_dump(), "customized": saved is not None}
    )


async def update(body: EditorSettingsRequest) -> EditorSettingsResource:
    await write_global_setting(SETTINGS_KEY, body.model_dump())
    return EditorSettingsResource({**body.model_dump(), "customized": True})
