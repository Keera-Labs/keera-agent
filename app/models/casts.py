import json

from fastapi_startkit.masoniteorm.models.caster import BaseCast


class NullableInt(BaseCast):
    def get(self, value):
        return None if value is None else int(value)

    def set(self, value):
        return self.get(value)


class NullableBool(BaseCast):
    def get(self, value):
        return None if value is None else bool(value)

    def set(self, value):
        return self.get(value)


class JsonCast(BaseCast):
    def set(self, value):
        if value is None:
            return None
        if isinstance(value, str):
            return value
        return json.dumps(value)


class JsonDict(JsonCast):
    def get(self, value):
        if value is None or value == "":
            return {}
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
        return {}
