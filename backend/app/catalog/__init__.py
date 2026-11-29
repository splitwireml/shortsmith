"""Model lists for the settings picker (docs/15-model-picker.md, "Model lists").

Each provider's own list in one row shape (rows.py), one file per provider. The server
makes every fetch; lists are free GETs, so practice mode makes them too. A list is kept
an hour per app (`app.state.catalog_cache`). A failure still answers, with the built-in
rows or [] and a plain `problem`, and a list with a problem is never kept, so a newly
added key shows the whole list at once.
"""

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.catalog import google, openai, openrouter, own_server, sunra
from app.config import Config

log = logging.getLogger(__name__)

# The kinds each provider lists (decision 9); anything else is a 422 at the route.
KINDS = {
    "google": ("text", "image", "video", "speech"),
    "openrouter": ("text", "image", "video", "speech"),
    "sunra": ("text", "image", "video", "speech"),
    "openai": ("text", "image", "speech"),
    "openai_compatible": ("text", "image", "speech"),
}
CACHE_SECONDS = 3600
# Each GET is small; a provider that is slow to answer fails instead of holding the page.
TIMEOUT_SECONDS = 10
_FETCH = {
    "openrouter": openrouter.models,
    "sunra": sunra.models,
    "openai": openai.models,
    "openai_compatible": own_server.models,
}
_NAMES = {"openrouter": "OpenRouter", "sunra": "Sunra", "openai": "OpenAI",
          "openai_compatible": "your server"}


@dataclass
class Kept:
    models: list[dict]
    fetched_at: str  # ISO 8601 UTC, when the list was fetched
    kept_at: float  # time.monotonic()


async def list_models(provider: str, kind: str, *, config: Config, cache: dict,
                      refresh: bool = False) -> dict:
    """{models, fetched_at, source, problem}; `provider` and `kind` are already in KINDS."""
    if provider == "google":
        return _built_in(google.rows(kind))
    if provider == "openai" and not config.openai_api_key.get_secret_value():
        return _built_in(openai.table(kind), "Add your OpenAI key to see every model.")
    if provider == "openai_compatible" and not config.openai_compatible_base_url.strip():
        return _built_in([], "Add your server's address under API keys.")
    # ponytail: kept per (provider, kind) alone; after a key or your server's address
    # changes, Refresh list (refresh=1) fetches it again.
    kept = cache.get((provider, kind))
    if kept and not refresh and time.monotonic() - kept.kept_at < CACHE_SECONDS:
        return {"models": kept.models, "fetched_at": kept.fetched_at, "source": "cache",
                "problem": None}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as http:
            models = await _FETCH[provider](kind, config, http)
    except Exception as error:  # whatever a provider answers, the page gets a plain problem
        # The class and status only: an error's own text can hold a key from a header.
        status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else ""
        log.warning("The %s %s model list did not load: %s %s", provider, kind,
                    type(error).__name__, status)
        fallback = openai.table(kind) if provider == "openai" else []
        return _built_in(fallback, _problem(provider, error))
    kept = Kept(models, datetime.now(UTC).isoformat(), time.monotonic())
    cache[(provider, kind)] = kept
    return {"models": models, "fetched_at": kept.fetched_at, "source": "live", "problem": None}


def _built_in(models: list[dict], problem: str | None = None) -> dict:
    # Nothing was fetched, so there is no time to give (decision 8).
    return {"models": models, "fetched_at": None, "source": "built_in", "problem": problem}


def _problem(provider: str, error: Exception) -> str:
    name = _NAMES[provider]
    if isinstance(error, httpx.HTTPStatusError) and error.response.status_code in (401, 403):
        return (f"Could not load {name}'s model list: it did not accept the key. "
                "Check it under API keys.")
    return f"Could not load {name}'s model list just now. Press Refresh list to try again."
