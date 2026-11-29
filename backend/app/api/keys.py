import re
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.api import this_computer
from app.config import Config, is_clean_address, save_keys
from app.providers import OPENAI_URL

router = APIRouter()


class KeyChanges(BaseModel):
    gemini: str | None = None
    openrouter: str | None = None
    sunra: str | None = None
    openai: str | None = None
    openai_compatible: str | None = None
    openai_compatible_base_url: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None


class KeyStatus(BaseModel):
    gemini: bool
    openrouter: bool
    sunra: bool
    openai: bool
    openai_compatible: bool
    openai_compatible_base_url: str


@router.get("/settings/keys")
def get_keys(request: Request) -> KeyStatus:
    config: Config = request.app.state.config
    return KeyStatus(
        gemini=bool(config.gemini_api_key.get_secret_value()),
        openrouter=bool(config.openrouter_api_key.get_secret_value()),
        sunra=bool(config.sunra_api_key.get_secret_value()),
        openai=bool(config.openai_api_key.get_secret_value()),
        openai_compatible=bool(config.openai_compatible_api_key.get_secret_value()),
        openai_compatible_base_url=config.openai_compatible_base_url,
    )


def _origin(address: str) -> tuple[str, str]:
    parts = urlsplit(address)
    return parts.scheme, parts.netloc.lower()


@router.put("/settings/keys", dependencies=[Depends(this_computer)])
def put_keys(request: Request, changes: KeyChanges) -> KeyStatus:
    config: Config = request.app.state.config
    values: dict[str, str] = {}
    for name, raw in changes.model_dump(exclude_none=True).items():
        value = raw.strip()
        if name == "openai_compatible_base_url":
            # The address is public, so it may hold no secret (an empty one clears it).
            if value and not is_clean_address(value):
                raise HTTPException(
                    422,
                    "Enter only an HTTP or HTTPS server address without a username, "
                    "password, query, or fragment.",
                )
            values[name] = value
            # Or on the next start the old OPENAI_BASE_URL would bring back an address
            # the user has just changed (config.py).
            values["openai_base_url"] = OPENAI_URL
        elif name == "google_client_id":
            if not re.fullmatch(r"[A-Za-z0-9._-]{1,200}\.apps\.googleusercontent\.com", value):
                raise HTTPException(
                    422,
                    "That doesn't look like a Google client ID. It ends in .apps.googleusercontent.com.",
                )
            values[name] = value
        else:
            is_google_secret = name == "google_client_secret"
            if not re.fullmatch(r"[A-Za-z0-9._~+/=:\-]{8,500}", value):
                raise HTTPException(
                    422,
                    "That doesn't look like a Google client secret. Paste only the secret itself."
                    if is_google_secret
                    else "That doesn't look like an API key. Paste only the key itself.",
                )
            values[name if is_google_secret else f"{name}_api_key"] = value

    old = config.openai_compatible_base_url
    new = values.get("openai_compatible_base_url")
    if old and new is not None and _origin(new) != _origin(old):
        # A key saved for one server never goes to another: moving clears it,
        # unless this save brings the new server's key.
        values.setdefault("openai_compatible_api_key", "")

    try:
        save_keys(config, values)
    except (OSError, UnicodeError):
        raise HTTPException(
            500, "Shortsmith could not save your changes. Check that the app folder is writable."
        ) from None
    return get_keys(request)
