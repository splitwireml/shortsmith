import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.api import this_computer
from app.config import Config, save_keys

router = APIRouter()


class KeyChanges(BaseModel):
    gemini: str | None = None
    openrouter: str | None = None
    sunra: str | None = None
    openai: str | None = None
    openai_base_url: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None


class KeyStatus(BaseModel):
    gemini: bool
    openrouter: bool
    sunra: bool
    openai: bool
    openai_base_url: str


@router.get("/settings/keys")
def get_keys(request: Request) -> KeyStatus:
    config: Config = request.app.state.config
    return KeyStatus(
        gemini=bool(config.gemini_api_key.get_secret_value()),
        openrouter=bool(config.openrouter_api_key.get_secret_value()),
        sunra=bool(config.sunra_api_key.get_secret_value()),
        openai=bool(config.openai_api_key.get_secret_value()),
        openai_base_url=config.openai_base_url,
    )


@router.put("/settings/keys", dependencies=[Depends(this_computer)])
def put_keys(request: Request, changes: KeyChanges) -> KeyStatus:
    values: dict[str, str] = {}
    for name, raw in changes.model_dump(exclude_none=True).items():
        value = raw.strip()
        if name == "openai_base_url":
            # The address is public. Do not let dotenv expand secrets into it on restart.
            if not re.fullmatch(r"https?://[^/@?#\s]+(?:/[^?#\s]*)?", value) or "${" in value:
                raise HTTPException(
                    422,
                    "Enter only an HTTP or HTTPS server address without a username, "
                    "password, query, or fragment.",
                )
            values[name] = value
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

    try:
        save_keys(request.app.state.config, values)
    except (OSError, UnicodeError):
        raise HTTPException(
            500, "Shortsmith could not save your changes. Check that the app folder is writable."
        ) from None
    return get_keys(request)
