"""Designed voices and speech: the second file allowed to import google-genai.

Call shapes are from docs/research.md §8, checked against the installed
google-genai 2.34.0 source: `client.aio.voices.create` is keyword-only
(`voice=…`, `store=…`), `gender` is optional, and the answer carries
`id` plus base64 `sample_audio.data`. Speech is an Interactions call
(`response_format` audio, `generation_config.speech_config=[{"voice": …}]`)
whose answer carries base64 WAV in `output_audio.data`. In practice
mode no call is made: the id is `practice-voice-{asset_id}` and both
the sample and a spoken line are a short ffmpeg tone, so the whole
flow can be walked for free. Speech may instead come from another
provider's preset voices (`app/providers/`, the dry-run fake in
practice); designed voices stay Google's. Callers record the cost.
"""

import asyncio
import base64
import dataclasses
import io
import wave

from google import genai
from google.genai import types

from app import practice, providers
from app.config import Config
from app.media import PROVIDERS, TIMEOUT_SECONDS, MediaResult
from app.models import Settings, UnitKind


def _client(config: Config) -> genai.Client:
    # The Voices API is v1beta (research §8); ask for it explicitly
    # instead of relying on the key-mode default staying v1beta.
    return genai.Client(
        api_key=config.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            api_version="v1beta", timeout=TIMEOUT_SECONDS * 1000
        ),
    )


def wav_seconds(data: bytes) -> float:
    """How long a WAV is, in seconds; 0 when it cannot be read as one."""
    try:
        with wave.open(io.BytesIO(data)) as wav:
            return wav.getnframes() / wav.getframerate()
    except (wave.Error, EOFError):
        return 0.0


def _usable_seconds(wav: bytes) -> float:
    # Rejected here, before the caller pays for a clip to mix it over.
    seconds = wav_seconds(wav)
    if seconds <= 0:
        raise RuntimeError(
            "The voice service did not return usable speech. Press Retry to try again."
        )
    return seconds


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
        sample = await asyncio.to_thread(practice.tone, 2.0)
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


async def speak(
    narration: str, voice_id: str, *, settings: Settings, config: Config
) -> MediaResult:
    """Speak one line; returns WAV bytes and its seconds.

    With Google `voice_id` is a designed voice; with another provider it
    is the narrator's preset voice name (Settings.narrator_voice).
    """
    if settings.voice_provider != "google":
        async with providers.client(
            settings.voice_provider, practice=settings.practice_mode, config=config
        ) as http:
            spoken = await PROVIDERS[settings.voice_provider].speech(
                http, narration, model=settings.voice_model, voice=voice_id
            )
        return dataclasses.replace(spoken, units=_usable_seconds(spoken.data))
    if settings.practice_mode:
        seconds = practice.spoken_seconds(narration)
        data = await asyncio.to_thread(practice.tone, seconds)
        return MediaResult(data=data, units=seconds, unit_kind=UnitKind.audio_seconds)
    client = _client(config)
    try:
        interaction = await client.aio.interactions.create(
            model=settings.voice_model,
            input=[
                {
                    "type": "user_input",
                    "content": [{"type": "text", "text": narration}],
                }
            ],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice_id}]},
            timeout=float(TIMEOUT_SECONDS),
        )
        audio = getattr(interaction, "output_audio", None)
        data = getattr(audio, "data", None) if audio is not None else None
        if not data:
            raise RuntimeError(
                "The voice service did not return any speech. Press Retry to try again."
            )
        wav = data if isinstance(data, bytes) else base64.b64decode(data)
        usage = getattr(interaction, "usage", None)
        input_tokens = int(getattr(usage, "total_input_tokens", 0) or 0)
    finally:
        await client.aio.aclose()
    return MediaResult(
        data=wav,
        units=_usable_seconds(wav),
        unit_kind=UnitKind.audio_seconds,
        input_tokens=input_tokens,
    )
