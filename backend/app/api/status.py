"""System check for the home page (H2): four checks, plain-language fixes.

The Gemini check, shown while anything runs on Google, proves the key
works with one free lookup (no generation, no charge). Each other
provider in use, for media or a wording step, adds a check that its key
is set; it is never tried, so it costs nothing. The YouTube check asks
`youtube.status()`, so an expired sign-in shows the plain reconnect
message (Y3) — no key or token is ever returned.
"""

import shutil

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from app import media, providers, youtube
from app.agents.base import NO_OPENROUTER_KEY
from app.config import Config
from app.db import get_session, get_settings
from app.models import Settings

router = APIRouter()

# Below this there is no room to keep making videos comfortably.
MIN_FREE_BYTES = 1_000_000_000


def _wording(settings: Settings) -> tuple[str, ...]:
    roles = ("planner", "reviewer", "analyst", "helper")
    return tuple(getattr(settings, f"{role}_provider") for role in roles)


def _in_use(settings: Settings) -> tuple[str, ...]:
    media_providers = (settings.video_provider, settings.image_provider, settings.voice_provider)
    return (*media_providers, *_wording(settings))


def _provider_checks(settings: Settings, config: Config) -> list[dict]:
    """One check per provider other than Google in use. A missing media key
    only matters with practice mode off: practice media never uses one."""
    checks = []
    for provider in dict.fromkeys(name for name in _in_use(settings) if name != "google"):
        if providers.api_key(provider, config):
            ok, message = True, f"{providers.NAMES[provider]} key found (not checked)"
        elif provider in _wording(settings):
            # The wording steps call for real, even in practice mode.
            ok, message = False, NO_OPENROUTER_KEY
        elif settings.practice_mode:
            # Practice is already on, so do not suggest turning it on.
            ok, message = True, (
                f"No {providers.NAMES[provider]} key was found. Add it in Settings, under API keys, "
                "before you turn practice mode off; practice mode needs no key."
            )
        else:
            ok, message = False, providers.no_key_message(provider)
        checks.append({"name": provider, "ok": ok, "message": message})
    return checks


def _gemini_check(config: Config) -> dict:
    key_found = bool(config.gemini_api_key.get_secret_value())
    verdict = media.check_key(config) if key_found else False
    gemini_ok = verdict is True
    if gemini_ok:
        gemini_message = "Your Gemini key works."
    elif not key_found:
        gemini_message = "No Gemini key yet. Add it in Settings, under API keys."
    elif verdict is None:
        gemini_message = (
            "We could not check your Gemini key just now because Google did "
            "not answer. Check your internet connection and try again."
        )
    else:
        gemini_message = (
            "Google did not accept your Gemini key. Check it in Settings, under API keys."
        )
    return {"name": "gemini", "ok": gemini_ok, "message": gemini_message}


@router.get("/status")
def status(request: Request, session: Session = Depends(get_session)) -> dict:
    config = request.app.state.config
    settings = get_settings(session)

    # Nothing else needs the Gemini key, so with nothing on Google it is not asked for.
    gemini = [_gemini_check(config)] if "google" in _in_use(settings) else []
    connection = youtube.status(config)
    youtube_ok = connection["connected"]
    if youtube_ok:
        youtube_message = (
            f"YouTube is connected to {connection['channel_title']}."
            if connection["channel_title"]
            else "YouTube is connected."
        )
    elif not youtube.can_connect(config):
        youtube_message = (
            "YouTube needs your Google client ID and secret before it can connect. "
            "Add them under Your YouTube channel in Settings."
        )
    elif connection["needs_reconnect"]:
        youtube_message = (
            "Your YouTube sign-in has expired. Press Connect YouTube to "
            "sign in again — until then, videos cannot be published."
        )
    else:
        youtube_message = (
            "YouTube is not connected yet. You can connect it when "
            "you are ready to publish."
        )
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    free = shutil.disk_usage(config.data_dir).free
    disk_ok = free >= MIN_FREE_BYTES

    checks = [
        *gemini,
        *_provider_checks(settings, config),
        {"name": "youtube", "ok": youtube_ok, "message": youtube_message},
        {
            "name": "ffmpeg",
            "ok": ffmpeg_ok,
            "message": (
                "ffmpeg is installed."
                if ffmpeg_ok
                else "ffmpeg was not found. Install it, then restart the app — "
                "Shortsmith needs it to join clips together."
            ),
        },
        {
            "name": "disk",
            "ok": disk_ok,
            "message": (
                f"You have {free / 1e9:.1f} GB of free space."
                if disk_ok
                else f"Only {free / 1e6:.0f} MB of free space is left. "
                "Free up space before making more videos."
            ),
        },
    ]
    return {
        "checks": checks,
        "onboarding_done": settings.onboarding_done,
        "practice_mode": settings.practice_mode,
    }
