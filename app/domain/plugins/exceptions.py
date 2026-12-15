class PluginError(Exception):
    pass


class PluginNotFoundError(PluginError):
    pass


class PluginValidationError(PluginError):
    pass


class PluginConflictError(PluginError):
    pass


class PluginHookError(PluginError):
    pass
