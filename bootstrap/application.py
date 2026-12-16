from pathlib import Path

from fastapi_startkit import Application
from fastapi_startkit.broadcasting import ReverbProvider
from fastapi_startkit.broadcasting.config import BroadcastingConfig
from fastapi_startkit.config import AppConfig
from fastapi_startkit.fastapi import FastAPIProvider
from fastapi_startkit.inertia import InertiaProvider
from fastapi_startkit.logging import LogProvider
from fastapi_startkit.masoniteorm import DatabaseProvider
from fastapi_startkit.mcp import McpProvider
from fastapi_startkit.skills import AISkillProvider
from fastapi_startkit.storage import StorageProvider
from fastapi_startkit.vite import ViteProvider
from fastapi_startkit_telescope import TelescopeProvider

from app.providers.app_provider import AppProvider
from app.providers.plugin_provider import PluginProvider
from app.providers.telescope_guard_provider import TelescopeGuardProvider
from app.providers.terminal_provider import TerminalProvider
from config.database import DatabaseConfig
from config.fastapi import FastAPIConfig
from config.logging import LoggingConfig
from config.storage import StorageConfig
from config.telescope import TelescopeConfig
from config.vite import ViteConfig

app = Application[AppConfig](
    base_path=Path(__file__).parent.parent,
    providers=[
        (LogProvider, LoggingConfig),
        (DatabaseProvider, DatabaseConfig),
        (FastAPIProvider, FastAPIConfig),
        (TelescopeProvider, TelescopeConfig()),
        TelescopeGuardProvider,
        McpProvider,
        AISkillProvider,
        (StorageProvider, StorageConfig),
        AppProvider,
        PluginProvider,
        TerminalProvider,
        (ViteProvider, ViteConfig),
        InertiaProvider,
        (ReverbProvider, BroadcastingConfig),
    ],
)
