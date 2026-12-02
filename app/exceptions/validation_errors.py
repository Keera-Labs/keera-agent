GENERAL_FIELD = "_"


class ValidationFailedError(Exception):
    def __init__(self, errors: dict[str, list[str]]):
        self.errors = errors
        super().__init__(self.message)

    @property
    def message(self) -> str:
        return next((messages[0] for messages in self.errors.values() if messages), "")


def field_error(field: str, message: str) -> ValidationFailedError:
    return ValidationFailedError({field: [message]})


def general_error(message: str) -> ValidationFailedError:
    return field_error(GENERAL_FIELD, message)
