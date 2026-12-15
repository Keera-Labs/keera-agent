import logging
import os
import subprocess
import sys

from fastapi.responses import JSONResponse

from app.application.api.settings.requests.open_directory_request import (
    SettingsOpenDirectoryRequest,
)

logger = logging.getLogger(__name__)


async def store(body: SettingsOpenDirectoryRequest) -> JSONResponse:
    raw_path = body.path.strip()
    if not raw_path:
        return JSONResponse({"error": "Directory path is required"}, status_code=422)
    expanded = os.path.expanduser(raw_path)
    if not os.path.isdir(expanded):
        return JSONResponse({"error": "Directory does not exist"}, status_code=422)
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen([opener, expanded])
    except OSError:
        logger.exception("Failed to open settings directory %s", expanded)
        return JSONResponse({"error": "Could not open directory"}, status_code=500)
    return JSONResponse({"data": {"opened": expanded}})
