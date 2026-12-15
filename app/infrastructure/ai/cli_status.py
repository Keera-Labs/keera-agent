import shutil

from app.ai import providers
from app.ai.provider import Provider
from app.utils.process_env import user_env


def detect_provider_cli_status(provider: Provider, path: str | None = None) -> dict:
    search_path = user_env().get("PATH") if path is None else path
    found = next(
        (binary for binary in provider.cli_binaries if shutil.which(binary, path=search_path)),
        None,
    )
    if found:
        label = (
            provider.cli_label
            if found == provider.cli_binaries[0] and provider.cli_label
            else f"{found} CLI"
        )
        return {
            "cli_available": True,
            "cli_binary": found,
            "cli_status": f"Connected · {label} found",
        }
    expected = provider.cli_binaries[0] if provider.cli_binaries else provider.slug
    return {
        "cli_available": False,
        "cli_binary": None,
        "cli_status": f"Not installed · {expected} CLI not found",
    }


def attach_cli_status(settings: dict, path: str | None = None) -> dict:
    search_path = user_env().get("PATH") if path is None else path
    enriched = []
    for entry in settings.get("providers", []):
        try:
            provider = providers.get(entry["slug"])
        except ValueError:
            enriched.append(entry)
            continue
        enriched.append({**entry, **detect_provider_cli_status(provider, path=search_path)})
    return {**settings, "providers": enriched}
