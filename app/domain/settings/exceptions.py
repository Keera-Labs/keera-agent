class SettingsError(Exception):
    pass


class McpServerValidationError(SettingsError):
    pass


class McpServerConflictError(SettingsError):
    pass


class TerminalSettingsValidationError(SettingsError):
    def __init__(self, message: str, errors: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.errors = errors or {"error": message}


class SettingsValidationError(SettingsError):
    pass
