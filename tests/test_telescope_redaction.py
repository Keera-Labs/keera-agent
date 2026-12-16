import json
import unittest

from app.services.telescope_redaction import MASK, redact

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
            "sessionId",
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
