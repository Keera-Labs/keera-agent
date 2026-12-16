import dataclasses
import json
import re
from typing import Any

MASK = "********"

SENSITIVE_KEY_PARTS = (
    "token",
    "secret",
    "password",
    "passwd",
    "apikey",
    "authorization",
    "auth",
    "cookie",
    "credential",
    "signature",
    "session",
    "bearer",
    "privatekey",
    "accesskey",
)
SENSITIVE_EXACT_KEYS = frozenset({"code", "oauthcode", "authcode"})

SECRET_VALUE_PATTERN = re.compile(
    r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bsk-[A-Za-z0-9_-]{16,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}",
    re.IGNORECASE,
)
URL_PARAMETER_PATTERN = re.compile(r"([?&])([^=&\s\"'#]+)=([^&\s\"'#]*)")


def normalise_key(key: Any) -> str:
    return re.sub(r"[-_\s]", "", str(key).lower())


def is_sensitive_key(key: Any) -> bool:
    normalised = normalise_key(key)
    return normalised in SENSITIVE_EXACT_KEYS or any(
        part in normalised for part in SENSITIVE_KEY_PARTS
    )


def redact_url_parameter(match: re.Match) -> str:
    separator, key, value = match.groups()
    return f"{separator}{key}={MASK if is_sensitive_key(key) else value}"


def redact_text(text: str) -> str:
    if text[:1] in ("{", "["):
        try:
            return json.dumps(redact(json.loads(text)))
        except ValueError:
            pass
    text = URL_PARAMETER_PATTERN.sub(redact_url_parameter, text)
    return SECRET_VALUE_PATTERN.sub(MASK, text)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: MASK if is_sensitive_key(key) else redact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_entry(entry: Any) -> Any:
    event = entry.event
    scrubbed = type(event).from_content(redact(event.to_content()))
    return dataclasses.replace(entry, event=scrubbed, tags=[redact_text(tag) for tag in entry.tags])


def install_redaction(telescope: Any) -> None:
    store = telescope.storage.store

    async def redacting_store(entries: list) -> None:
        await store([redact_entry(entry) for entry in entries])

    telescope.storage.store = redacting_store
