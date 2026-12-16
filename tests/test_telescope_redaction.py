import asyncio
import json
import time
import unittest
from unittest import mock

from fastapi_startkit_telescope.events import (
    EVENT_TYPES,
    CacheEvent,
    ClientRequestEvent,
    Entry,
    ExceptionEvent,
    LogEvent,
    QueryEvent,
    RequestEvent,
    SpanEvent,
)

from app.services import telescope_redaction
from app.services.telescope_redaction import (
    MASK,
    REDACTION_FAILED,
    install_redaction,
    redact,
)

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTYifQ.c2lnbmF0dXJlMTIzNDU"
GITHUB_TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4"
GITHUB_PAT = "github_pat_" + "11ABCDEFG0abcdefghijklmnop"
OPENAI_KEY = "sk-" + "proj1234567890abcdefghij"
SLACK_TOKEN = "xoxb-" + "1234567890-abcdefghij"


class TestRedactKeys(unittest.TestCase):
    def test_header_names_are_matched_after_normalisation(self):
        for name in [
            "X-Auth-Token",
            "x_auth_token",
            "Authorization",
            "Set-Cookie",
            "X-Hub-Signature-256",
        ]:
            self.assertEqual({name: MASK}, redact({name: "secret"}), name)

    def test_camel_case_and_separator_variants_are_matched(self):
        for key in [
            "apiToken",
            "api-key",
            "API_KEY",
            "api key",
            "accessKey",
            "privateKey",
            "clientSecret",
        ]:
            self.assertEqual({key: MASK}, redact({key: "secret"}), key)

    def test_password_credential_session_and_bearer_keys_are_matched(self):
        for key in [
            "password",
            "passwd",
            "user_credentials",
            "sessionKey",
            "bearer",
            "authorization",
        ]:
            self.assertEqual({key: MASK}, redact({key: "secret"}), key)

    def test_code_is_matched_only_as_an_exact_key(self):
        for key in ["code", "oauth_code", "authCode", "OAuthCode"]:
            self.assertEqual({key: MASK}, redact({key: "abc"}), key)
        for key in ["status_code", "encoding", "codec", "zipcode"]:
            self.assertEqual({key: "abc"}, redact({key: "abc"}), key)

    def test_benign_keys_are_kept(self):
        benign = {
            "title": "t",
            "status": "open",
            "description": "d",
            "path": "/x",
            "name": "n",
            "id": 1,
        }
        self.assertEqual(benign, redact(benign))

    def test_whole_subtree_of_a_secret_key_is_masked(self):
        self.assertEqual(
            {"authorization": MASK}, redact({"authorization": {"scheme": "x", "value": "y"}})
        )

    def test_nested_objects_and_arrays_are_redacted(self):
        data = {
            "items": [{"apiToken": "a", "title": "t"}, [{"password": "p"}]],
            "meta": {"inner": {"secret": "s"}},
        }
        self.assertEqual(
            {
                "items": [{"apiToken": MASK, "title": "t"}, [{"password": MASK}]],
                "meta": {"inner": {"secret": MASK}},
            },
            redact(data),
        )

    def test_json_encoded_strings_are_redacted_by_key(self):
        encoded = json.dumps({"x-auth-token": "t", "accept": "json"})
        self.assertEqual({"accept": "json", "x-auth-token": MASK}, json.loads(redact(encoded)))


class TestRedactValues(unittest.TestCase):
    def assertScrubbed(self, secret: str, text: str):
        cleaned = redact(text)
        self.assertNotIn(secret, cleaned)
        self.assertIn(MASK, cleaned)

    def test_bearer_and_basic_credentials(self):
        self.assertScrubbed("abc123def456", "sent Authorization: Bearer abc123def456")
        self.assertScrubbed("dXNlcjpwYXNzd29yZA==", "header was Basic dXNlcjpwYXNzd29yZA==")

    def test_known_token_prefixes(self):
        for secret in [GITHUB_TOKEN, GITHUB_PAT, OPENAI_KEY, SLACK_TOKEN]:
            self.assertScrubbed(secret, f"value={secret} end")

    def test_jwt_shaped_strings(self):
        self.assertScrubbed(JWT, f"cookie {JWT}")

    def test_sql_binding_values_are_scrubbed(self):
        bindings = json.dumps(["name", GITHUB_TOKEN, 5])
        self.assertNotIn(GITHUB_TOKEN, redact(bindings))

    def test_sensitive_query_parameters_inside_urls(self):
        cleaned = redact("https://x.test/cb?code=oauth123&state=ok&apiToken=tok999&page=2")
        for secret in ["oauth123", "tok999"]:
            self.assertNotIn(secret, cleaned)
        self.assertIn("state=ok", cleaned)
        self.assertIn("page=2", cleaned)

    def test_plain_text_is_untouched(self):
        text = "SELECT * FROM tasks WHERE title = 'fix code review'"
        self.assertEqual(text, redact(text))

    def test_non_string_scalars_pass_through(self):
        self.assertEqual([1, 2.5, None, True], redact([1, 2.5, None, True]))


class TestKeyObfuscation(unittest.TestCase):
    def test_punctuation_zero_width_soft_hyphen_and_fullwidth_variants_are_matched(self):
        for key in [
            "api.key",
            "to\u200bken",
            "pass\u00adword",
            "\uff54\uff4f\uff4b\uff45\uff4e",
            "\ufeffsecret",
        ]:
            self.assertEqual({key: MASK}, redact({key: "secret"}), repr(key))

    def test_usage_and_readability_keys_are_kept(self):
        kept = {
            "author": "a",
            "input_tokens": 5,
            "output_tokens": 6,
            "max_tokens": 7,
            "total_tokens": 8,
            "session_id": 12,
            "authority": "x",
        }
        self.assertEqual(kept, redact(kept))

    def test_auth_word_and_token_compounds_are_still_matched(self):
        for key in [
            "auth",
            "authHeader",
            "oauth",
            "access_token",
            "refresh_tokens",
            "x-auth-token",
        ]:
            self.assertEqual({key: MASK}, redact({key: "v"}), key)


class TestJsonInStrings(unittest.TestCase):
    def test_leading_whitespace_and_bom_do_not_hide_json(self):
        for prefix in [" ", "\n\t", "\ufeff", "\ufeff \n"]:
            cleaned = redact(prefix + json.dumps({"password": "hunter2", "title": "t"}))
            self.assertNotIn("hunter2", cleaned, repr(prefix))
            self.assertIn("t", cleaned)


class TestFreeText(unittest.TestCase):
    def assertValuesMasked(self, text: str, *secrets: str):
        cleaned = redact(text)
        for secret in secrets:
            self.assertNotIn(secret, cleaned, text)

    def test_key_value_pairs_in_text(self):
        self.assertValuesMasked("password=hunter2 token: abcdef12345", "hunter2", "abcdef12345")

    def test_quoted_and_json_like_pairs(self):
        self.assertValuesMasked(
            """failed {"apiToken": "tok 123", 'secret': 'a b'}""", "tok 123", "a b"
        )

    def test_separated_by_comma_semicolon_and_ampersand(self):
        self.assertValuesMasked("a=1;password=p1,token=t2&secret=s3 end", "p1", "t2", "s3")

    def test_authorization_header_in_text(self):
        self.assertValuesMasked("Authorization: Bearer abcdefgh12345", "abcdefgh12345")

    def test_sql_text_assignments(self):
        self.assertValuesMasked(
            "UPDATE agents SET api_token='zzz-secret-1' WHERE id=3", "zzz-secret-1"
        )

    def test_benign_pairs_and_status_code_are_kept(self):
        text = "title=hello status: ok exit code=1 path=/x"
        self.assertEqual(text, redact(text))

    def test_url_userinfo_and_fragment_tokens(self):
        cleaned = redact(
            "clone https://user:p4ssw0rd@host.test/r.git and https://x.test/cb#access_token=frag123&state=ok"
        )
        self.assertNotIn("p4ssw0rd", cleaned)
        self.assertNotIn("frag123", cleaned)
        self.assertIn("state=ok", cleaned)


def log_entry(message: str) -> Entry:
    event = LogEvent(level="INFO", logger="x", message=message)
    return Entry(event=event, batch_id="b", created_at=None, tags=["t"])


def query_entry(sql: str, bindings) -> Entry:
    event = QueryEvent(
        span_id="s",
        parent_id=None,
        title="QUERY",
        start_ms=0.0,
        duration_ms=1.0,
        sql=sql,
        bindings=bindings,
        table="agents",
    )
    return Entry(event=event, batch_id="b", created_at=None)


class FakeTelescope:
    def __init__(self):
        self.stored: list[Entry] = []
        self.storage = mock.Mock()
        self.storage.store = self.store

    async def store(self, entries):
        self.stored.extend(entries)


def stored_through_redaction(*entries: Entry) -> list[Entry]:
    telescope = FakeTelescope()
    install_redaction(telescope)
    asyncio.run(telescope.storage.store(list(entries)))
    return telescope.stored


class TestQueryBindings(unittest.TestCase):
    def test_positional_bindings_are_masked_when_sql_names_a_sensitive_column(self):
        sql = "UPDATE agents SET api_token = ? WHERE id = ?"
        [entry] = stored_through_redaction(query_entry(sql, ["plain-secret", 4]))
        self.assertNotIn("plain-secret", json.dumps(entry.event.bindings))

    def test_insert_bindings_are_masked_when_a_column_is_sensitive(self):
        sql = "INSERT INTO agents (name, relay_token_hash) VALUES (?, ?)"
        [entry] = stored_through_redaction(query_entry(sql, ["n1", "hash-value"]))
        self.assertNotIn("hash-value", json.dumps(entry.event.bindings))

    def test_json_encoded_bindings_are_masked(self):
        sql = "SELECT * FROM t WHERE password = ?"
        [entry] = stored_through_redaction(query_entry(sql, json.dumps(["pw-secret"])))
        self.assertNotIn("pw-secret", json.dumps(entry.event.bindings))

    def test_bindings_of_benign_statements_are_kept(self):
        sql = "UPDATE agents SET name = ? WHERE id = ?"
        [entry] = stored_through_redaction(query_entry(sql, ["visible", 4]))
        self.assertEqual(["visible", 4], entry.event.bindings)


class TestRedactionFailure(unittest.TestCase):
    def test_a_raising_redactor_never_stores_the_raw_payload(self):
        entry = log_entry("raw-secret-payload")
        with mock.patch.object(telescope_redaction, "redact", side_effect=ValueError("boom")):
            with self.assertLogs("app.services.telescope_redaction", "WARNING") as logs:
                stored = stored_through_redaction(entry)
        self.assertNotIn("raw-secret-payload", json.dumps([e.event.to_content() for e in stored]))
        self.assertNotIn("raw-secret-payload", "".join(logs.output))
        self.assertEqual(["INFO"], [e.event.level for e in stored])

    def test_deeply_nested_content_never_stores_the_raw_payload(self):
        nested: dict = {"leaf": "deep-secret"}
        for _ in range(3000):
            nested = {"n": nested}
        event = LogEvent(level="INFO", logger="x", message="m", exception=None)
        entry = Entry(event=event, batch_id="b", created_at=None)
        object.__setattr__(event, "message", nested)
        stored = stored_through_redaction(entry)
        self.assertEqual(1, len(stored))
        self.assertNotIn("deep-secret", repr(stored[0].event))

    def test_huge_strings_are_truncated(self):
        [entry] = stored_through_redaction(log_entry("x" * 500_000))
        self.assertLess(len(entry.event.message), 70_000)


class TestUsageCounterAllowance(unittest.TestCase):
    def test_numeric_usage_counters_are_readable(self):
        data = {
            "max_tokens": 5,
            "maxTokens": 5,
            "input_token": 5,
            "input_tokens": 1.5,
            "session_id": 12,
        }
        self.assertEqual(data, redact(data))

    def test_string_or_container_values_under_usage_names_are_masked(self):
        for value in ["secret", ["a"], {"a": 1}]:
            self.assertEqual({"max_tokens": MASK}, redact({"max_tokens": value}))
        self.assertEqual({"maxTokens": MASK}, redact({"maxTokens": "x"}))
        self.assertEqual({"session_id": MASK}, redact({"session_id": "abc"}))

    def test_prefixed_or_suffixed_usage_names_are_masked_even_when_numeric(self):
        for key in ["refresh_input_token", "api_cache_token", "usage_token_secret"]:
            self.assertEqual({key: MASK}, redact({key: "x"}), key)
            self.assertEqual({key: MASK}, redact({key: 5}), key)


class TestExtraSensitiveKeys(unittest.TestCase):
    def test_additional_key_names_are_masked(self):
        for key in [
            "passphrase",
            "sessionid",
            "PHPSESSID",
            "jwt",
            "sshKey",
            "pwd",
            "pw",
            "otp",
            "pin",
            "sid",
            "key",
            "ssh_key",
        ]:
            self.assertEqual({key: MASK}, redact({key: "v"}), key)

    def test_look_alike_words_are_kept(self):
        kept = {
            "pinned": True,
            "spin": 1,
            "keyboard": "x",
            "pwned": 0,
            "sidebar": "left",
            "options": "o",
        }
        self.assertEqual(kept, redact(kept))

    def test_pw_assignments_in_sql_mask_bindings(self):
        [entry] = stored_through_redaction(
            query_entry("UPDATE users SET pw=%s WHERE id=%s", ["hunter2", 4])
        )
        self.assertNotIn("hunter2", json.dumps(entry.event.bindings))


class TestFreeTextValueExtent(unittest.TestCase):
    def assertValuesMasked(self, text: str, *secrets: str):
        cleaned = redact(text)
        for secret in secrets:
            self.assertNotIn(secret, cleaned, text)
        return cleaned

    def test_unquoted_multi_word_values_are_masked_to_the_end_of_the_line(self):
        self.assertValuesMasked("secret = a1 b2 c3", "a1", "b2", "c3")

    def test_value_stops_at_the_next_pair(self):
        cleaned = self.assertValuesMasked("password=p1 p2,title=visible", "p1", "p2")
        self.assertIn("title=visible", cleaned)

    def test_value_stops_at_a_newline_and_ampersand(self):
        cleaned = self.assertValuesMasked(
            "token=t1 t2\nnext line\nsecret=s1&page=2", "t1", "t2", "s1"
        )
        self.assertIn("next line", cleaned)
        self.assertIn("page=2", cleaned)

    def test_escaped_quotes_inside_quoted_values(self):
        cleaned = self.assertValuesMasked('password: "x \\" y z" end', "x", " y", "z")
        self.assertIn("end", cleaned)

    def test_doubled_quotes_inside_quoted_values(self):
        cleaned = self.assertValuesMasked("password = 'it''s a secret' tail", "it", "secret")
        self.assertIn("tail", cleaned)

    def test_cookie_header_values_are_masked_across_all_pairs(self):
        self.assertValuesMasked("Cookie: a=1; b=2; c=3", "a=1", "b=2", "c=3")
        self.assertValuesMasked("Set-Cookie: sid=abc; Path=/; HttpOnly", "abc")

    def test_numeric_usage_pairs_in_text_are_readable(self):
        text = "max_tokens=5 input_tokens: 7 title=ok"
        self.assertEqual(text, redact(text))


def deep(depth: int = 3000) -> dict:
    nested: dict = {"leaf": "deep-secret"}
    for _ in range(depth):
        nested = {"n": nested}
    return nested


def span_fields(**extra) -> dict:
    return {
        "span_id": "s1",
        "parent_id": None,
        "title": "T",
        "start_ms": 0.0,
        "duration_ms": 1.0,
        **extra,
    }


def sample_events() -> dict:
    payload = deep()
    span = SpanEvent(**span_fields(kind="request", label="deep-secret", attributes=payload))
    return {
        "request": RequestEvent(
            method="GET",
            path="/deep-secret",
            route="/r",
            status=500,
            duration_ms=2.0,
            user="deep-secret",
            request=payload,
            span=span,
        ),
        "query": QueryEvent(**span_fields(sql="select deep-secret", bindings=payload, table="t")),
        "client_request": ClientRequestEvent(
            **span_fields(label="deep-secret", request_body=payload, url="http://x/deep-secret")
        ),
        "cache": CacheEvent(**span_fields(key=payload)),
        "span": span,
        "exception": ExceptionEvent(
            type="ValueError", message="deep-secret", stacktrace="deep-secret", frames=[payload]
        ),
        "log": LogEvent(level="INFO", logger="x", message=payload),
    }


class TestPlaceholderForEveryEventType(unittest.TestCase):
    def test_every_event_type_is_covered(self):
        self.assertEqual(set(EVENT_TYPES), set(sample_events()))

    def test_a_deep_payload_stores_a_valid_placeholder_without_raw_data(self):
        for entry_type, event in sample_events().items():
            with (
                self.subTest(entry_type),
                self.assertLogs("app.services.telescope_redaction", "WARNING") as logs,
            ):
                [stored] = stored_through_redaction(
                    Entry(event=event, batch_id="b", created_at=None)
                )
            self.assertEqual(entry_type, stored.event.entry_type)
            content = stored.event.to_content()
            self.assertNotIn("deep-secret", json.dumps(content, default=repr))
            type(stored.event).from_content(json.loads(json.dumps(content, default=repr)))
            self.assertIn("stored a placeholder", "".join(logs.output))
            self.assertNotIn("dropped", "".join(logs.output))

    def test_request_placeholder_keeps_non_sensitive_metadata(self):
        [stored] = stored_through_redaction(
            Entry(event=sample_events()["request"], batch_id="b", created_at=None)
        )
        self.assertEqual(
            ("GET", 500, 2.0), (stored.event.method, stored.event.status, stored.event.duration_ms)
        )
        self.assertEqual(REDACTION_FAILED, stored.event.path)

    def test_a_dropped_entry_takes_its_whole_batch_with_it(self):
        broken = Entry(event=log_entry("x").event, batch_id="a", created_at=None)
        sibling = Entry(event=log_entry("y").event, batch_id="a", created_at=None)
        other = Entry(event=log_entry("z").event, batch_id="b", created_at=None)
        with (
            mock.patch.object(telescope_redaction, "scrub_entry", side_effect=ValueError),
            mock.patch.object(
                telescope_redaction,
                "placeholder_event",
                side_effect=lambda event: 1 / 0 if event is broken.event else event,
            ),
        ):
            with self.assertLogs("app.services.telescope_redaction", "WARNING") as logs:
                stored = stored_through_redaction(broken, sibling, other)
        self.assertEqual({"b"}, {entry.batch_id for entry in stored})
        self.assertIn("dropped the entry", "".join(logs.output))


class TestOverlappingAndCliPairs(unittest.TestCase):
    def assertValuesMasked(self, text: str, *secrets: str):
        cleaned = redact(text)
        for secret in secrets:
            self.assertNotIn(secret, cleaned, text)
        return cleaned

    def test_pair_inside_a_quoted_value_of_another_key(self):
        self.assertValuesMasked("INSERT name='password=hunter2' x", "hunter2")

    def test_pair_chained_after_another_key(self):
        self.assertValuesMasked("data=password=hunter2", "hunter2")

    def test_space_separated_long_flags(self):
        cleaned = self.assertValuesMasked(
            "run --password hunter2 --token abc123 --name keep", "hunter2", "abc123"
        )
        self.assertIn("--name keep", cleaned)

    def test_short_password_flag(self):
        self.assertValuesMasked("mysql -u root -p hunter2 db", "hunter2")

    def test_flag_followed_by_another_flag_is_untouched(self):
        self.assertEqual("run --token --verbose", redact("run --token --verbose"))

    def test_quoted_flag_value(self):
        self.assertValuesMasked("run --secret 'a b c' done", "a b c")


MAX_SECONDS = 1.0


def timed(text: str) -> tuple[str, float]:
    started = time.perf_counter()
    cleaned = redact(text)
    return cleaned, time.perf_counter() - started


class TestAdversarialInputsStayLinear(unittest.TestCase):
    def assertFast(self, text: str, secret: str | None = None):
        cleaned, elapsed = timed(text)
        self.assertLess(
            elapsed, MAX_SECONDS, f"{text[:20]!r}... len={len(text)} took {elapsed:.2f}s"
        )
        if secret is not None:
            self.assertNotIn(secret, cleaned)

    def test_repeated_equals_signs(self):
        for size in (16_384, 65_536):
            self.assertFast("a=" * (size // 2))

    def test_chained_assignments_and_form_bodies(self):
        self.assertFast("a=a=" * 8_000)
        self.assertFast("&".join(f"k{i}=v{i}" for i in range(3_000)))

    def test_flag_floods(self):
        for size in (16_384, 65_536):
            self.assertFast("--x " * (size // 4))
            self.assertFast("-a " * (size // 3))

    def test_repeated_sensitive_keys(self):
        for size in (16_384, 65_536):
            self.assertFast(" password=" * (size // 10), "password=x")

    def test_quote_and_backslash_floods(self):
        for size in (16_384, 65_536):
            self.assertFast('"' * size)
            self.assertFast("'" * size)
            self.assertFast("\\" * size)
            self.assertFast('password="' + "\\" * size)
            self.assertFast("password='" + "'" * size)

    def test_comma_and_space_floods(self):
        for size in (16_384, 65_536):
            self.assertFast("," * size)
            self.assertFast(" " * size)
            self.assertFast("token=" + ", " * (size // 2))
            self.assertFast("cookie=" + "a, " * (size // 3))

    def test_repeated_prefixes(self):
        for size in (16_384, 65_536):
            self.assertFast("token:" * (size // 6))
            self.assertFast("Bearer " * (size // 7))
            self.assertFast("eyJ" * (size // 3))
            self.assertFast("://a:" * (size // 5))
            self.assertFast("?a" * (size // 2))
            self.assertFast("#a&" * (size // 3))
            self.assertFast("?" * size)

    def test_long_opaque_strings(self):
        for size in (16_384, 65_536):
            self.assertFast("A" * size)
            self.assertFast("ey" + "a" * size + ".")
            self.assertFast("[" * 900)

    def test_secrets_are_still_masked_amid_noise(self):
        noise = "a=" * 4_000
        cleaned, _ = timed(f"{noise} password=hunter2 {noise}")
        self.assertNotIn("hunter2", cleaned)


class TestShortFlagAndKeyNarrowing(unittest.TestCase):
    def test_attached_password_flag_values_are_masked(self):
        cleaned = redact("mysql -u root -phunter2 db")
        self.assertNotIn("hunter2", cleaned)
        self.assertIn("-u root", cleaned)
        self.assertNotIn("PW9", redact("tool --host h -PPW9xyz"))

    def test_attached_password_flag_is_masked_even_as_the_only_flag(self):
        for text in ["mysql -phunter2 db", "mysqldump -phunter2", "-phunter", "run -Phunter2"]:
            self.assertNotIn("hunter", redact(text), text)

    def test_hyphenated_words_and_negative_numbers_are_kept(self):
        text = "a well-phrased reply, offset -5, range -p"
        self.assertEqual(text, redact(text))

    def test_compound_key_names_stay_readable_for_short_values(self):
        kept = {
            "cache.key": "users",
            "sort_key": "name",
            "primary_key": "id",
            "foreign_key": "user_id",
            "shortcut_key": "k",
        }
        self.assertEqual(kept, redact(kept))

    def test_bare_and_qualified_keys_are_masked(self):
        for key in [
            "key",
            "Key",
            "api_key",
            "ssh_key",
            "private.key",
            "secret_key",
            "signing_key",
            "encryption-key",
        ]:
            self.assertEqual({key: MASK}, redact({key: "v"}), key)

    def test_opaque_long_values_under_compound_keys_are_masked(self):
        self.assertEqual({"cache_key": MASK}, redact({"cache_key": "a" * 20}))
        self.assertEqual(
            {"cache_key": "has some spaces in a long value"},
            redact({"cache_key": "has some spaces in a long value"}),
        )


class TestSecondPairAfterUnquotedSecret(unittest.TestCase):
    def test_a_following_quoted_pair_is_masked_in_its_own_right(self):
        for text, secrets in [
            ('password=hunter2 secret="topsecret"', ["hunter2", "topsecret"]),
            ('password=hunter2 token="abc def"', ["hunter2", "abc def"]),
            ("password=hunter2 secret='q r' tail", ["hunter2", "q r"]),
            ("password=hunter2 secret=topsecret", ["hunter2", "topsecret"]),
        ]:
            cleaned = redact(text)
            for secret in secrets:
                self.assertNotIn(secret, cleaned, text)

    def test_benign_pairs_after_a_secret_value_are_still_handled(self):
        cleaned = redact('password=hunter2 title="kept" token="x"')
        self.assertNotIn("hunter2", cleaned)
        self.assertNotIn('"x"', cleaned)

    def test_inputs_stay_linear(self):
        for text in [
            'password=x secret="y" ' * 3000,
            "password=x " + "secret=y " * 7000,
            "password=x" + " " * 60000 + 'token="y"',
            'secret="a" ' * 5000,
            "a=b " * 16000,
        ]:
            cleaned, elapsed = timed(text)
            self.assertLess(elapsed, MAX_SECONDS, text[:30])
            self.assertNotIn("=y", cleaned.replace("=********", ""))
