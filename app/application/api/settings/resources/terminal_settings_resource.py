from fastapi_startkit.jsonapi import JsonResource


class TerminalSettingsResource(JsonResource[dict]):
    type = "terminal_settings"

    def __init__(self, settings: dict) -> None:
        super().__init__(settings)
        self.id = "terminal"

    def to_attributes(self) -> dict:
        return dict(self.model)
