import dataclasses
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
)
SENSITIVE_KEY_WORDS = frozenset({"auth", "oauth"})
SENSITIVE_EXACT_KEYS = frozenset({"code", "oauthcode", "authcode"})
USAGE_TOKEN_COUNT = re.compile(
    r"(?:input|output|max|total|prompt|completion|usage|cache|cached|reasoning)tokens?"
)
PLACEHOLDER_STRING_KEYS = frozenset({"method", "level", "logger", "type", "title", "span_status"})

SECRET_VALUE_PATTERN = re.compile(
    r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bsk-[A-Za-z0-9_-]{16,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}",
    re.IGNORECASE,
)
URL_USERINFO_PATTERN = re.compile(r"(://[^/\s:@]+:)[^@\s/]+(@)")
URL_PARAMETER_PATTERN = re.compile(r"([?&#])([^=&#\s\"']+)=([^&#\s\"']*)")
KEY_VALUE_PATTERN = re.compile(
    r"""(?P<key>["']?[\w.\-]{1,64}["']?)(?P<separator>\s*[=:]\s*)"""
    r"""(?P<value>"[^"]*"|'[^']*'|[^\s&,;"')\]}]+)"""
)
SQL_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def key_words(key: Any) -> list[str]:
    text = unicodedata.normalize("NFKC", str(key))
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    return re.findall(r"[a-z0-9]+", text.lower())


def is_sensitive_key(key: Any, exact: bool = True) -> bool:
    words = key_words(key)
    joined = "".join(words)
    if exact and joined in SENSITIVE_EXACT_KEYS:
        return True
    remainder = USAGE_TOKEN_COUNT.sub("", joined)
    return (
        any(part in remainder for part in SENSITIVE_KEY_PARTS)
        or bool(SENSITIVE_KEY_WORDS.intersection(words))
        or ("session" in joined and "key" in joined)
    )


def redact_url_parameter(match: re.Match) -> str:
    separator, key, value = match.groups()
    return f"{separator}{key}={MASK if is_sensitive_key(key) else value}"


def redact_key_value(match: re.Match) -> str:
    key = match.group("key")
    if not is_sensitive_key(key.strip("\"'"), exact=False):
        return match.group(0)
    return f"{key}{match.group('separator')}{MASK}"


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
    return KEY_VALUE_PATTERN.sub(redact_key_value, text)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: MASK if is_sensitive_key(key) else redact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def sql_names_sensitive_column(sql: str) -> bool:
    return any(is_sensitive_key(name) for name in SQL_IDENTIFIER_PATTERN.findall(sql))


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
    return REDACTION_FAILED


def placeholder_entry(entry: Any) -> Any:
    event = entry.event
    content = {
        field.name: placeholder_value(field.name, getattr(event, field.name))
        for field in dataclasses.fields(event)
    }
    return dataclasses.replace(entry, event=type(event).from_content(content), tags=[])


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
        logger.warning(
            "Telescope entry redaction failed (%s); stored a placeholder", type(error).__name__
        )
    try:
        return placeholder_entry(entry)
    except Exception as error:
        logger.warning("Telescope placeholder failed (%s); dropped the entry", type(error).__name__)
        return None


def install_redaction(telescope: Any) -> None:
    store = telescope.storage.store

    async def redacting_store(entries: list) -> None:
        redacted = [redact_entry(entry) for entry in entries]
        await store([entry for entry in redacted if entry is not None])

    telescope.storage.store = redacting_store
