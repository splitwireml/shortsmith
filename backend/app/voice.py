"""Designed voices: the second file allowed to import google-genai.

Call shapes are from docs/research.md §8, checked against the installed
google-genai 2.34.0 source: `client.aio.voices.create` is keyword-only
(`voice=…`, `store=…`), `gender` is optional, and the answer carries
`id` plus base64 `sample_audio.data`. In practice mode no call is made:
the id is `practice-voice-{asset_id}` and the sample is a short ffmpeg
tone, so the whole flow can be walked for free. Callers record the cost.
Speaking a line with a voice (`speak`) is sprint A3, not here yet.
"""

import asyncio
import base64
import tempfile
from pathlib import Path

from google import genai
from google.genai import types

from app.config import Config
from app.media import TIMEOUT_SECONDS
from app.models import Settings
from app.stitch import run_ffmpeg


def _client(config: Config) -> genai.Client:
    # The Voices API is v1beta (research §8); ask for it explicitly
    # instead of relying on the key-mode default staying v1beta.
    return genai.Client(
        api_key=config.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            api_version="v1beta", timeout=TIMEOUT_SECONDS * 1000
        ),
    )


def _practice_sample() -> bytes:
    """A two-second tone as a WAV, so the voice card has something to play."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        run_ffmpeg(
            [
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-ar", "24000", "-ac", "1", str(path),
            ],
            "Making the practice voice sample",
        )
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


async def create_voice(
    *,
    asset_id: int,
    name: str,
    prompt: str,
    gender: str,
    language: str,
    settings: Settings,
    config: Config,
) -> tuple[str, bytes]:
    """Design one stored voice; returns its Google id and WAV sample."""
    if settings.practice_mode:
        sample = await asyncio.to_thread(_practice_sample)
        return f"practice-voice-{asset_id}", sample
    voice: dict = {
        "type": "prompted",
        "display_name": name,
        "language_code": language,
        "model": settings.voice_model,
        "prompted": {"input": prompt},
    }
    if gender:  # optional in the SDK; omit it entirely when unset
        voice["gender"] = gender
    client = _client(config)
    try:
        created = await client.aio.voices.create(store=True, voice=voice)
        sample = getattr(created, "sample_audio", None)
        data = getattr(sample, "data", None) if sample is not None else None
        if not getattr(created, "id", None) or not data:
            raise RuntimeError(
                "The voice service did not return a voice. Press Retry to try again."
            )
        wav = data if isinstance(data, bytes) else base64.b64decode(data)
        return str(created.id), wav
    finally:
        await client.aio.aclose()


async def delete_voice(voice_id: str, *, config: Config) -> None:
    """Delete a stored voice. Practice ids never left this laptop."""
    if not voice_id or voice_id.startswith("practice-"):
        return
    client = _client(config)
    try:
        # The SDK's `id` is the voicesId path segment, so the bare
        # `voice_…` id goes here (research §8), not `voices/voice_…`.
        await client.aio.voices.delete(id=voice_id)
    finally:
        await client.aio.aclose()
