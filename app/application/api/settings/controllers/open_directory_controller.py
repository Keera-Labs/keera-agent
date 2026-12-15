import logging
import os
import subprocess
import sys
from pathlib import Path

from fastapi.responses import JSONResponse

from app.application.api.settings.requests.open_directory_request import (
    SettingsOpenDirectoryRequest,
)
from app.domain.settings.services.global_settings_service import (
    DEFAULT_SETTINGS,
    read_global_settings,
)

logger = logging.getLogger(__name__)


async def _allowed_config_dirs() -> set[Path]:
    settings = await read_global_settings()
    candidates = [
        *DEFAULT_SETTINGS["provider_config_dirs"].values(),
        *(settings.get("provider_config_dirs") or {}).values(),
    ]
    return {
        Path(os.path.expanduser(candidate.strip())).resolve()
        for candidate in candidates
        if isinstance(candidate, str) and candidate.strip()
    }


def _is_app_bundle(path: Path) -> bool:
    return path.suffix.lower() == ".app"


def _opener_command(resolved: Path) -> list[str]:
    if sys.platform == "darwin":
        return ["open", "--", str(resolved)]
    return ["xdg-open", str(resolved)]


async def store(body: SettingsOpenDirectoryRequest) -> JSONResponse:
    raw_path = body.path.strip()
    if not raw_path:
        return JSONResponse({"error": "Directory path is required"}, status_code=422)
    expanded = Path(os.path.expanduser(raw_path))
    resolved = expanded.resolve()
    if _is_app_bundle(expanded) or _is_app_bundle(resolved):
        return JSONResponse({"error": "Application bundles cannot be opened"}, status_code=422)
    if resolved not in await _allowed_config_dirs():
        return JSONResponse(
            {"error": "Directory is not an allowed provider config folder"}, status_code=403
        )
    if not resolved.is_dir():
        return JSONResponse({"error": "Directory does not exist"}, status_code=422)
    try:
        subprocess.Popen(
            _opener_command(resolved),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        logger.exception("Failed to open settings directory %s", resolved)
        return JSONResponse({"error": "Could not open directory"}, status_code=500)
    return JSONResponse({"data": {"opened": str(resolved)}})
