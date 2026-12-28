import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx
from fastapi import FastAPI
from fastapi_startkit_telescope import Telescope
from fastapi_startkit_telescope.http import build_router
from fastapi_startkit_telescope.instrumentation import TelescopeMiddleware
from fastapi_startkit_telescope.storage import TelescopeStorage

from app.middleware.telescope_local_only_middleware import TelescopeLocalOnlyMiddleware
from app.services.telescope_redaction import install_redaction
from app.services.telescope_rules import register_rejections, rejects_query
from config.telescope import TelescopeConfig
from tests.test_case import TestCase

MASK = "********"
IGNORED_HOOK_PATHS = ["/api/claude-stopped", "/api/agent-hook-events"]
SENSITIVE_PATHS = ["/api/settings/general", "/api/mcp-servers", "/mcp", "/api/plugins"]
POLLING_PATHS = ["/api/projects/1/usage", "/api/agents/1/output", "/build/assets/app.js"]


class FakeQuery:
    def __init__(self, table: str):
        self.table = table


class TelescopeTestCase(TestCase):
    max_entries = 500

    async def asyncSetUp(self):
        await super().asyncSetUp()
        register_rejections()
        self.config = TelescopeConfig(enabled=True)
        self.config.storage.prune.max_entries = self.max_entries
        self.telescope = self.build_telescope(self.config)
        await self.telescope.storage.clear()
        self.api = self.build_api(self.telescope)

    async def asyncTearDown(self):
        await self.telescope.storage.clear()
        Telescope.reset_rejections()
        await super().asyncTearDown()

    def build_telescope(self, config: TelescopeConfig) -> Telescope:
        connection = config.storage.database.connection
        storage = TelescopeStorage(
            lambda: self.get_application().make("db").connection(connection),
            connection,
            tables=config.storage.database.tables,
        )
        telescope = Telescope(config, storage, app_name="keera-test", environment="local")
        install_redaction(telescope)
        return telescope

    def build_api(self, telescope: Telescope) -> FastAPI:
        from routes.api import router as api_router
        from routes.web import router as web_router

        api = FastAPI()
        api.add_middleware(TelescopeMiddleware, telescope=telescope)
        api.add_middleware(TelescopeLocalOnlyMiddleware, path=telescope.path)
        api.include_router(build_router(telescope))
        api.include_router(api_router.router)
        api.include_router(web_router.router)
        return api

    def asgi_client(self, client_host: str = "127.0.0.1") -> httpx.AsyncClient:
        transport = httpx.ASGITransport(
            app=self.api, client=(client_host, 5000), raise_app_exceptions=False
        )
        return httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:4545")

    async def recorded(self) -> list:
        return await self.telescope.storage.entries("", "all", 200)

    async def recorded_paths(self) -> list[str]:
        entries = await self.telescope.storage.entries("", "all", 200)
        return [entry["path"] for entry in entries]


class TestTelescopeConfig(TestCase):
    def test_disabled_unless_explicitly_enabled(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TELESCOPE_ENABLED", None)
            self.assertFalse(TelescopeConfig().enabled)

    def test_enabled_by_environment_flag(self):
        with mock.patch.dict(os.environ, {"TELESCOPE_ENABLED": "true"}):
            self.assertTrue(TelescopeConfig().enabled)

    def test_retention_is_bounded(self):
        prune = TelescopeConfig().storage.prune
        self.assertEqual(24, prune.hours)
        self.assertEqual(500, prune.max_entries)

    def test_hook_and_polling_endpoints_are_ignored_by_default(self):
        ignored = TelescopeConfig().ingestion.ignore_paths
        for path in IGNORED_HOOK_PATHS:
            self.assertIn(path, ignored)

    def test_sensitive_headers_and_parameters_are_redacted_by_default(self):
        request = TelescopeConfig().ingestion.request
        for name in ["authorization", "cookie", "x-api-key", "x-keera-agent-token"]:
            self.assertIn(name, request.redact_headers)
        for name in ["password", "token", "env", "headers", "api_key"]:
            self.assertIn(name, request.redact_parameters)

    def test_sensitive_tables_are_not_recorded(self):
        for table in ["mcp_servers", "global_settings", "plugins", "terminal_outputs"]:
            self.assertTrue(rejects_query(FakeQuery(table)))
        self.assertFalse(rejects_query(FakeQuery("projects")))


class TestTelescopeDisabled(TestCase):
    async def test_provider_is_not_registered_by_default(self):
        self.assertFalse(self.get_application().has("telescope"))

    async def test_dashboard_api_is_absent(self):
        response = await self.get("/telescope/api/entries")

        self.assertEqual(404, response.status_code)

    async def test_existing_endpoints_still_work(self):
        response = await self.get("/api/projects")

        response.assert_ok()


class TestTelescopeEnabled(TelescopeTestCase):
    async def test_dashboard_shell_is_served(self):
        async with self.asgi_client() as client:
            response = await client.get("/telescope")

        self.assertEqual(200, response.status_code)
        self.assertIn("text/html", response.headers["content-type"])

    async def test_dashboard_is_not_reachable_from_a_non_loopback_client(self):
        async with self.asgi_client("10.1.2.3") as client:
            shell = await client.get("/telescope")
            entries = await client.get("/telescope/api/entries")

        self.assertEqual(404, shell.status_code)
        self.assertEqual(404, entries.status_code)

    async def test_application_traffic_is_unaffected_for_non_loopback_clients(self):
        async with self.asgi_client("10.1.2.3") as client:
            response = await client.get("/api/projects")

        self.assertEqual(200, response.status_code)

    async def test_requests_are_recorded_and_listed(self):
        async with self.asgi_client() as client:
            await client.get("/api/projects")
            listing = await client.get("/telescope/api/entries")

        paths = [entry["path"] for entry in listing.json()["entries"]]
        self.assertIn("/api/projects", paths)

    async def test_headers_query_and_body_secrets_are_redacted(self):
        async with self.asgi_client() as client:
            await client.post(
                "/api/projects?token=query-secret&keep=visible",
                json={"password": "body-secret", "env": {"API_KEY": "env-secret"}, "name": "x"},
                headers={
                    "Authorization": "Bearer header-secret",
                    "Cookie": "session=cookie-secret",
                    "X-Api-Key": "key-secret",
                },
            )

        async with self.asgi_client() as client:
            listing = (await client.get("/telescope/api/entries")).json()["entries"]
            self.assertEqual(1, len(listing))
            detail = (await client.get(f"/telescope/api/entries/{listing[0]['id']}")).json()
        content = detail["entry"]["content"]
        request = content["request"]
        self.assertEqual(MASK, request["query"]["token"])
        self.assertEqual("visible", request["query"]["keep"])
        for header in ["authorization", "cookie", "x-api-key"]:
            self.assertEqual(MASK, request["headers"][header])
        self.assertEqual(MASK, request["payload"]["password"])
        self.assertEqual(MASK, request["payload"]["env"])
        self.assertEqual("x", request["payload"]["name"])
        stored = str(content)
        for secret in [
            "query-secret",
            "body-secret",
            "env-secret",
            "header-secret",
            "cookie-secret",
        ]:
            self.assertNotIn(secret, stored)

    async def test_unlisted_secret_shapes_are_redacted_in_stored_rows(self):
        secrets = ["xat-secret", "oauth-code-secret", "camel-secret", "dash-secret", "authz-secret"]
        async with self.asgi_client() as client:
            await client.post(
                "/api/projects?code=oauth-code-secret&page=2",
                json={
                    "apiToken": "camel-secret",
                    "api-key": "dash-secret",
                    "authorization": "authz-secret",
                    "nested": [{"deep": {"clientSecret": "xat-secret"}}],
                    "title": "visible-title",
                    "status": "open",
                },
                headers={"X-Auth-Token": "xat-secret"},
            )
            listing = (await client.get("/telescope/api/entries")).json()["entries"]
            detail = (await client.get(f"/telescope/api/entries/{listing[0]['id']}")).json()

        stored = json.dumps(detail)
        for secret in secrets:
            self.assertNotIn(secret, stored)
        request = detail["entry"]["content"]["request"]
        self.assertEqual("visible-title", request["payload"]["title"])
        self.assertEqual("open", request["payload"]["status"])
        self.assertEqual("2", request["query"]["page"])

    async def test_secret_values_in_stored_text_are_redacted(self):
        token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4"
        async with self.asgi_client() as client:
            await client.post("/api/projects", json={"name": f"note Bearer abcdef123456 {token}"})
            listing = (await client.get("/telescope/api/entries")).json()["entries"]
            detail = (await client.get(f"/telescope/api/entries/{listing[0]['id']}")).json()

        stored = json.dumps(detail)
        self.assertNotIn(token, stored)
        self.assertNotIn("abcdef123456", stored)

    async def test_hook_endpoints_are_not_recorded(self):
        async with self.asgi_client() as client:
            for path in IGNORED_HOOK_PATHS:
                await client.post(path, json={})
            await client.get("/api/projects")

        self.assertEqual(["/api/projects"], await self.recorded_paths())

    async def test_sensitive_endpoints_are_not_recorded(self):
        async with self.asgi_client() as client:
            for path in SENSITIVE_PATHS:
                await client.get(path, headers={"Authorization": "Bearer secret"})
            await client.get("/api/projects")

        self.assertEqual(["/api/projects"], await self.recorded_paths())

    async def test_polling_and_asset_requests_are_not_recorded(self):
        async with self.asgi_client() as client:
            for path in POLLING_PATHS:
                await client.get(path)
            await client.get("/api/projects")

        self.assertEqual(["/api/projects"], await self.recorded_paths())

    async def test_existing_hook_endpoint_still_responds(self):
        async with self.asgi_client() as client:
            response = await client.post("/api/claude-stopped", json={})

        self.assertEqual(200, response.status_code)


class TestTelescopePruning(TelescopeTestCase):
    max_entries = 3

    async def test_entries_are_capped_at_the_configured_maximum(self):
        async with self.asgi_client() as client:
            for _ in range(6):
                await client.get("/api/projects")

        self.assertLessEqual(len(await self.recorded()), self.max_entries)


BOOT_SCRIPT = """
import sys
from pathlib import Path

from fastapi_startkit.application import Application
from fastapi_startkit.fastapi import FastAPIProvider
from fastapi_startkit.masoniteorm import DatabaseProvider

from app.providers.telescope_guard_provider import TELESCOPE_PROVIDER
from config.database import DatabaseConfig
from config.fastapi import FastAPIConfig

app = Application(
    base_path=Path(sys.argv[1]),
    providers=[
        (DatabaseProvider, DatabaseConfig),
        (FastAPIProvider, FastAPIConfig),
        TELESCOPE_PROVIDER,
    ],
)
print("telescope=" + str(app.has("telescope")))
"""


class TestTelescopeDotenvConfiguration(unittest.TestCase):
    def boots_with_dotenv(self, extra_lines: str) -> bool:
        environment = {
            key: value
            for key, value in os.environ.items()
            if key not in {"PYTEST_CURRENT_TEST", "APP_ENV"} and not key.startswith("TELESCOPE_")
        }
        environment["PYTHONPATH"] = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, ".env").write_text(f"APP_ENV=local\n{extra_lines}")
            result = subprocess.run(
                [sys.executable, "-c", BOOT_SCRIPT, directory],
                capture_output=True,
                text=True,
                env=environment,
                cwd=os.getcwd(),
            )
        self.assertEqual(0, result.returncode, result.stderr)
        return "telescope=True" in result.stdout

    def test_dotenv_flag_enables_telescope(self):
        self.assertTrue(self.boots_with_dotenv("TELESCOPE_ENABLED=true\n"))

    def test_false_dotenv_flag_keeps_telescope_off(self):
        self.assertFalse(self.boots_with_dotenv("TELESCOPE_ENABLED=false\n"))

    def test_absent_flag_keeps_telescope_off(self):
        self.assertFalse(self.boots_with_dotenv(""))
