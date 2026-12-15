class SettingsError(Exception):
    pass


class McpServerValidationError(SettingsError):
    pass


class McpServerConflictError(SettingsError):
    pass
