import re

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import Config, save_keys

router = APIRouter()


class KeyChanges(BaseModel):
    gemini: str | None = None
    openrouter: str | None = None
    sunra: str | None = None
    openai: str | None = None
    openai_base_url: str | None = None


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


@router.put("/settings/keys")
def put_keys(request: Request, changes: KeyChanges) -> KeyStatus:
    if request.url.hostname not in ("127.0.0.1", "localhost"):
        raise HTTPException(403, "Keys can only be changed from this computer.")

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
        else:
            if not re.fullmatch(r"[A-Za-z0-9._~+/=:\-]{8,500}", value):
                raise HTTPException(
                    422, "That doesn't look like an API key. Paste only the key itself."
                )
            values[f"{name}_api_key"] = value

    try:
        save_keys(request.app.state.config, values)
    except (OSError, UnicodeError):
        raise HTTPException(
            500, "Shortsmith could not save your API keys. Check that the app folder is writable."
        ) from None
    return get_keys(request)
