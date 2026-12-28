import dataclasses
import functools
import json
import logging
import re
import unicodedata
from typing import Any

logger = logging.getLogger(__name__)

MASK = "********"
REDACTION_FAILED = "[redaction failed]"
MAX_TEXT_LENGTH = 65536
JSON_PREFIX_CHARACTERS = "﻿ \t\r\n"

SENSITIVE_KEY_PARTS = (
    "token",
    "secret",
    "password",
    "passwd",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "signature",
    "bearer",
    "privatekey",
    "accesskey",
    "passphrase",
    "sessionid",
    "phpsessid",
    "jwt",
    "sshkey",
    "pwd",
)
SENSITIVE_KEY_WORDS = frozenset({"auth", "oauth", "sid", "pw", "pin", "otp"})
KEY_QUALIFIERS = frozenset(
    {"api", "ssh", "private", "access", "secret", "encryption", "signing", "auth"}
)
OPAQUE_VALUE_MIN_LENGTH = 17
SENSITIVE_EXACT_KEYS = frozenset({"code", "oauthcode", "authcode"})
NUMERIC_READABLE_KEY = re.compile(
    r"(?:(?:input|output|max|total|prompt|completion|usage|cache|cached|reasoning)tokens?|sessionid)"
)
NUMBER_TEXT = re.compile(r"-?\d+(?:\.\d+)?")
NO_VALUE = object()
PLACEHOLDER_STRING_KEYS = frozenset(
    {
        "method",
        "level",
        "logger",
        "type",
        "title",
        "span_status",
        "kind",
        "route",
        "span_id",
        "parent_id",
        "trace_id",
    }
)

SECRET_VALUE_PATTERN = re.compile(
    r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bsk-[A-Za-z0-9_-]{16,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\beyJ[A-Za-z0-9_-]{5,}+\.[A-Za-z0-9_-]{5,}+\.[A-Za-z0-9_-]{5,}+",
    re.IGNORECASE,
)
URL_USERINFO_PATTERN = re.compile(r"(://[^/\s:@]+:)[^@\s/]+(@)")
URL_PARAMETER_PATTERN = re.compile(r"([?&#])([^=&#?\s\"']{1,128}+)=([^&#\s\"']*)")
KEY_VALUE_PATTERN = re.compile(
    r"""(?<![\w.\-])(?P<key>["']?[\w.\-]{1,64}+["']?)(?P<separator>\s*[=:]\s*)"""
)
VALUE_PROBE_PATTERN = re.compile(r"""["']?([^\s&,;"')\]}]{0,40})""")
ATTACHED_PASSWORD_FLAG_PATTERN = re.compile(r"""(?<![\w-])(?P<flag>-[pP])(?P<value>[^\s"'-]\S*)""")
NEXT_PAIR_PATTERN = re.compile(r"""\s*["']?(?P<key>[\w.\-]{1,64}+)["']?\s*[=:]""")
CLI_FLAG_PATTERN = re.compile(
    r"""(?<![\w-])(?P<flag>--?[A-Za-z][\w-]{0,64}+)(?P<separator>\s+)(?P<value>"[^"]*"|'[^']*'|[^\s"']+)"""
)
UNQUOTED_VALUE_STOPS = "\n&;\"')]}"
SQL_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def key_words(key: Any) -> list[str]:
    text = unicodedata.normalize("NFKC", str(key))
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    return re.findall(r"[a-z0-9]+", text.lower())


def typed(text: str) -> Any:
    return float(text) if NUMBER_TEXT.fullmatch(text) else text


@functools.lru_cache(maxsize=4096)
def classify_key(key: str, exact: bool) -> str:
    words = key_words(key)
    joined = "".join(words)
    if NUMERIC_READABLE_KEY.fullmatch(joined):
        return "numeric"
    if exact and joined in SENSITIVE_EXACT_KEYS:
        return "sensitive"
    qualified_key = any(
        word == "key" and (index == 0 and len(words) == 1 or words[index - 1] in KEY_QUALIFIERS)
        for index, word in enumerate(words)
    )
    if (
        any(part in joined for part in SENSITIVE_KEY_PARTS)
        or bool(SENSITIVE_KEY_WORDS.intersection(words))
        or qualified_key
        or ("session" in joined and "key" in joined)
    ):
        return "sensitive"
    return "opaque" if "key" in words else "benign"


def is_sensitive_key(key: Any, exact: bool = True, value: Any = NO_VALUE) -> bool:
    kind = classify_key(str(key), exact)
    if kind == "numeric":
        return not isinstance(value, (int, float))
    if kind == "opaque":
        return (
            isinstance(value, str)
            and len(value) >= OPAQUE_VALUE_MIN_LENGTH
            and not any(character.isspace() for character in value)
        )
    return kind == "sensitive"


def probe_value(text: str, position: int) -> Any:
    return typed(VALUE_PROBE_PATTERN.match(text, position).group(1))


def redact_url_parameter(match: re.Match) -> str:
    separator, key, value = match.groups()
    return f"{separator}{key}={MASK if is_sensitive_key(key, value=typed(value)) else value}"


def quoted_value_end(text: str, start: int) -> int:
    quote = text[start]
    index = start + 1
    while index < len(text) and text[index] != "\n":
        if text[index] == "\\":
            index += 2
        elif text[index] == quote:
            if text[index + 1 : index + 2] != quote:
                return index + 1
            index += 2
        else:
            index += 1
    return min(index, len(text))


def starts_sensitive_pair(text: str, position: int) -> bool:
    pair = NEXT_PAIR_PATTERN.match(text, position)
    return pair is not None and is_sensitive_key(
        pair.group("key"), exact=False, value=probe_value(text, pair.end())
    )


def unquoted_value_end(text: str, start: int, until_newline: bool) -> int:
    index = start
    while index < len(text) and text[index] != "\n":
        character = text[index]
        if not until_newline:
            if character in UNQUOTED_VALUE_STOPS:
                break
            if character == "," and NEXT_PAIR_PATTERN.match(text, index + 1):
                break
            if (
                character.isspace()
                and not text[index - 1].isspace()
                and starts_sensitive_pair(text, index)
            ):
                break
        index += 1
    return index


def secret_value_end(text: str, start: int, key: str) -> int:
    if text[start : start + 1] in ('"', "'"):
        return quoted_value_end(text, start)
    return unquoted_value_end(text, start, until_newline="cookie" in "".join(key_words(key)))


def redact_key_values(text: str) -> str:
    pieces = []
    position = 0
    while match := KEY_VALUE_PATTERN.search(text, position):
        pieces.append(text[position : match.start()])
        key = match.group("key").strip("\"'")
        value_start = match.end()
        if is_sensitive_key(key, exact=False, value=probe_value(text, value_start)):
            pieces.append(f"{match.group('key')}{match.group('separator')}{MASK}")
            position = max(secret_value_end(text, value_start, key), value_start)
        else:
            pieces.append(match.group(0))
            position = value_start
    pieces.append(text[position:])
    return "".join(pieces)


def redact_cli_flag(match: re.Match) -> str:
    flag = match.group("flag")
    value = match.group("value")
    sensitive = flag == "-p" or is_sensitive_key(flag.lstrip("-"), exact=False, value=typed(value))
    if value.startswith("-") or not sensitive:
        return match.group(0)
    return f"{flag}{match.group('separator')}{MASK}"


def redact_attached_password_flags(text: str) -> str:
    return ATTACHED_PASSWORD_FLAG_PATTERN.sub(lambda match: f"{match.group('flag')}{MASK}", text)


def redact_text(text: str) -> str:
    if len(text) > MAX_TEXT_LENGTH:
        text = text[:MAX_TEXT_LENGTH] + "[truncated]"
    if text.lstrip(JSON_PREFIX_CHARACTERS)[:1] in ("{", "["):
        try:
            return json.dumps(redact(json.loads(text.lstrip(JSON_PREFIX_CHARACTERS))))
        except ValueError:
            pass
    text = SECRET_VALUE_PATTERN.sub(MASK, text)
    text = URL_USERINFO_PATTERN.sub(rf"\1{MASK}\2", text)
    text = URL_PARAMETER_PATTERN.sub(redact_url_parameter, text)
    text = redact_key_values(text)
    text = CLI_FLAG_PATTERN.sub(redact_cli_flag, text)
    return redact_attached_password_flags(text)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: MASK if is_sensitive_key(key, value=item) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def sql_names_sensitive_column(sql: str) -> bool:
    return any(is_sensitive_key(name, value=0) for name in SQL_IDENTIFIER_PATTERN.findall(sql))


def mask_all(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.dumps(mask_all(json.loads(value)))
        except ValueError:
            return MASK
    if isinstance(value, (list, tuple)):
        return [MASK for _ in value]
    if isinstance(value, dict):
        return {key: MASK for key in value}
    return MASK


def mask_sensitive_bindings(content: dict[str, Any]) -> dict[str, Any]:
    sql = content.get("sql")
    if isinstance(sql, str) and "bindings" in content and sql_names_sensitive_column(sql):
        content = {**content, "bindings": mask_all(content["bindings"])}
    attributes = content.get("attributes")
    if isinstance(attributes, dict):
        statement = attributes.get("db.statement")
        if isinstance(statement, str) and sql_names_sensitive_column(statement):
            content = {
                **content,
                "attributes": {**attributes, "db.params": mask_all(attributes.get("db.params"))},
            }
    return content


def placeholder_value(key: str, value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if key in PLACEHOLDER_STRING_KEYS else REDACTION_FAILED
    if isinstance(value, dict):
        return {}
    if isinstance(value, (list, tuple)):
        return []
    if dataclasses.is_dataclass(value):
        return placeholder_event(value)
    return REDACTION_FAILED


def placeholder_event(event: Any) -> Any:
    changes = {
        field.name: placeholder_value(field.name, getattr(event, field.name))
        for field in dataclasses.fields(event)
        if field.init
    }
    return dataclasses.replace(event, **changes)


def scrub_entry(entry: Any) -> Any:
    event = entry.event
    content = redact(mask_sensitive_bindings(event.to_content()))
    return dataclasses.replace(
        entry,
        event=type(event).from_content(content),
        tags=[redact_text(tag) for tag in entry.tags],
    )


def redact_entry(entry: Any) -> Any | None:
    try:
        return scrub_entry(entry)
    except Exception as error:
        scrub_error = type(error).__name__
    try:
        placeholder = dataclasses.replace(entry, event=placeholder_event(entry.event), tags=[])
    except Exception as error:
        logger.warning(
            "Telescope redaction failed (%s) and no placeholder could be built (%s); dropped the entry",
            scrub_error,
            type(error).__name__,
        )
        return None
    logger.warning("Telescope redaction failed (%s); stored a placeholder instead", scrub_error)
    return placeholder


def redact_entries(entries: list) -> list:
    redacted = [(entry, redact_entry(entry)) for entry in entries]
    dropped_batches = {entry.batch_id for entry, result in redacted if result is None}
    return [
        result
        for entry, result in redacted
        if result is not None and entry.batch_id not in dropped_batches
    ]


def install_redaction(telescope: Any) -> None:
    store = telescope.storage.store

    async def redacting_store(entries: list) -> None:
        await store(redact_entries(entries))

    telescope.storage.store = redacting_store
