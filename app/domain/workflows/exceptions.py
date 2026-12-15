class WorkflowError(Exception):
    pass


class WorkflowValidationError(WorkflowError):
    pass


class WorkflowConflictError(WorkflowError):
    pass
