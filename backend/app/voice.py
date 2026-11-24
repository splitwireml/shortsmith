"""Designed voices and speech: the second file allowed to import google-genai.

Call shapes are from docs/research.md §8, checked against the installed
google-genai 2.34.0 source: `client.aio.voices.create` is keyword-only
(`voice=…`, `store=…`), `gender` is optional, and the answer carries
`id` plus base64 `sample_audio.data`. Speech is an Interactions call
(`response_format` audio, `generation_config.speech_config=[{"voice": …}]`)
whose answer carries base64 WAV in `output_audio.data`. In practice
mode no call is made: the id is `practice-voice-{asset_id}` and both
the sample and a spoken line are a short ffmpeg tone, so the whole
flow can be walked for free. Callers record the cost.
"""

import asyncio
import base64
import io
import tempfile
import wave
from pathlib import Path

from google import genai
from google.genai import types

from app.config import Config
from app.media import TIMEOUT_SECONDS, MediaResult
from app.models import Settings, UnitKind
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


def _practice_tone(seconds: float) -> bytes:
    """A tone of `seconds` as a WAV: a voice sample, or a spoken line."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        run_ffmpeg(
            [
                "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                "-ar", "24000", "-ac", "1", str(path),
            ],
            "Making the practice voice",
        )
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


def wav_seconds(data: bytes) -> float:
    """How long a WAV is, in seconds; 0 when it cannot be read as one."""
    try:
        with wave.open(io.BytesIO(data)) as wav:
            return wav.getnframes() / wav.getframerate()
    except (wave.Error, EOFError):
        return 0.0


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
        sample = await asyncio.to_thread(_practice_tone, 2.0)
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
    """Speak one line with a designed voice; returns WAV bytes and its seconds."""
    if settings.practice_mode:
        # About as long as the line would take to say, so the mix is honest.
        seconds = len(narration.split()) / 2.5
        data = await asyncio.to_thread(_practice_tone, seconds)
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
    # Reject it here, before the caller pays for a clip to mix it over.
    seconds = wav_seconds(wav)
    if seconds <= 0:
        raise RuntimeError(
            "The voice service did not return usable speech. Press Retry to try again."
        )
    return MediaResult(
        data=wav,
        units=seconds,
        unit_kind=UnitKind.audio_seconds,
        input_tokens=input_tokens,
    )
