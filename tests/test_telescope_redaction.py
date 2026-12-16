import asyncio
import json
import unittest
from unittest import mock

from fastapi_startkit_telescope.events import Entry, LogEvent, QueryEvent

from app.services import telescope_redaction
from app.services.telescope_redaction import MASK, install_redaction, redact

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
            "session_id": "abc",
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
