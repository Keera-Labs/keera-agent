class TaskError(Exception):
    pass


class TaskRuleRejected(TaskError):
    pass


class StaleTaskWrite(TaskRuleRejected):
    pass
