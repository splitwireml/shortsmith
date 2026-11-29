"""Video clips and pictures: one of two files that import google-genai.

Google's real calls use the Interactions API exactly as in docs/research.md §1–2:
video always asks for `delivery: "uri"` and downloads through the Files
API, with a long timeout because latency is undocumented. In practice
mode Google's calls make a coloured test file with ffmpeg instead (V5) —
free, instant, no network. Other providers chosen in Settings take the
same inputs in `app/providers/`; in practice mode their real request
code runs against the dry-run fake. Callers record the cost; practice
results are recorded at $0. Designed voices live in `voice.py`, the
other file allowed to import the SDK.
"""

import asyncio
import base64
import dataclasses
import tempfile
from collections.abc import Sequence
from pathlib import Path

from google import genai
from google.genai import types

from app import practice, providers
from app.config import Config
from app.models import Settings, UnitKind

# MediaResult and PaidButNotDelivered live with the providers (so they need not
# import this file) and stay importable from here, where callers look for them.
from app.providers import (
    TIMEOUT_SECONDS,
    MediaResult,
    PaidButNotDelivered,
    openai_compat,
    openrouter,
    sunra,
)
from app.stitch import run_ffmpeg

# The media providers other than Google, by their Settings name. OpenAI and your
# own server make no clips, so the settings API never lets them be the video provider.
PROVIDERS = {
    "openrouter": openrouter,
    "sunra": sunra,
    "openai": openai_compat,
    "openai_compatible": openai_compat,
}


def _client(config: Config) -> genai.Client:
    return genai.Client(
        api_key=config.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000),
    )


def check_key(config: Config) -> bool | None:
    """Whether Google accepts the key: True, False, or None if unanswered.

    A free metadata lookup on the planner model (its Settings default),
    with a short timeout so the home page never waits on it. An HTTP
    rejection is False (the key itself); no answer at all — offline,
    timeout, unknown model — is None, so the UI can say it could not
    check instead of blaming the key. No key configured is False.
    """
    if not config.gemini_api_key.get_secret_value():
        return False
    client = genai.Client(
        api_key=config.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(timeout=5_000),
    )
    try:
        client.models.get(model=Settings().planner_model)
        return True
    except Exception as exc:  # noqa: BLE001 — sorted into an answer below
        return False if getattr(exc, "code", None) in (400, 401, 403) else None
    finally:
        client.close()


def _input_tokens(interaction) -> int:
    # Older fakes (and some answers) carry no usage at all; that is 0
    # known input tokens, never a reason to fail a finished picture.
    usage = getattr(interaction, "usage", None)
    return int(getattr(usage, "total_input_tokens", 0) or 0)


def _image_part(data: bytes) -> dict:
    return {
        "type": "image",
        "data": base64.b64encode(data).decode(),
        "mime_type": "image/png",
    }


async def wait_for_file(files, name: str, *, failed: str, slow: str) -> types.File:
    """Poll a Files API file until Google has finished processing it.

    `name` may be a file name or a full Files URI; the SDK extracts the
    name either way. Shared by clip download here and review upload in
    `agents/reviewer.py` — the two waits differ only in their messages.
    """
    for _ in range(120):
        remote = await files.get(name=name)
        state = getattr(remote.state, "name", str(remote.state))
        if state == "ACTIVE":
            return remote
        if state == "FAILED":
            raise RuntimeError(failed)
        await asyncio.sleep(5)
    raise RuntimeError(slow)


async def _download_video(client: genai.Client, uri: str) -> bytes:
    await wait_for_file(
        client.aio.files,
        uri,
        failed="The video service could not finish this clip. Press Retry to try again.",
        slow="The clip took too long to prepare. Press Retry to try again.",
    )
    data = await client.aio.files.download(file=uri)
    if not data:
        raise RuntimeError("The finished clip could not be downloaded. Press Retry to try again.")
    return data


def _to_png(data: bytes) -> bytes:
    """The picture as PNG, converted only when it is not PNG already.

    The picture service may answer JPEG (its only listed output type);
    storage and the clip reference both promise PNG, so normalize here,
    once, where the bytes arrive.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        src = Path(tmp.name)
        src.write_bytes(data)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        dst = Path(tmp.name)
    try:
        run_ffmpeg(["-i", str(src), "-frames:v", "1", str(dst)], "Converting the picture")
        return dst.read_bytes()
    finally:
        src.unlink(missing_ok=True)
        dst.unlink(missing_ok=True)


async def generate_clip(
    prompt: str,
    seconds: int,
    *,
    resolution: str,
    settings: Settings,
    config: Config,
    references: list[tuple[str, bytes]] | tuple[tuple[str, bytes], ...] = (),
    frames: Sequence[bytes] = (),
) -> MediaResult:
    """One clip of `seconds` seconds.

    `frames` are PNG bytes: the start frame, then the end frame when
    there is one. `references` are (label, PNG bytes) subject
    references. Every picture is sent first and then named in order
    in the text part, as the Omni guide asks (research §1, §8–9):
    each input's role in plain words. Another video provider gets the
    same inputs (docs/08-providers.md).
    """
    if not 3 <= seconds <= 15:
        raise RuntimeError("A clip must be between 3 and 15 seconds long.")
    if settings.video_provider != "google":
        async with providers.client(
            settings.video_provider, practice=settings.practice_mode, config=config
        ) as http:
            return await PROVIDERS[settings.video_provider].clip(
                http, prompt, seconds, model=settings.video_model, resolution=resolution,
                frames=frames, references=references,
            )
    if settings.practice_mode:
        data = await asyncio.to_thread(practice.clip, prompt, seconds)
        return MediaResult(data=data, units=float(seconds), unit_kind=UnitKind.video_seconds)
    if frames:
        if len(frames) > 1:
            words = (
                "Picture 1 is the first frame of this clip and picture 2 is its "
                "last frame: animate smoothly from the first to the last."
            )
        else:
            words = "Picture 1 is the first frame of this clip: animate smoothly from it."
        for i, (label, _) in enumerate(references):
            words += f" Picture {len(frames) + i + 1} shows {label}, so they keep their face."
        ask: str | list = [
            *(_image_part(data) for data in frames),
            *(_image_part(data) for _, data in references),
            {"type": "text", "text": f"{words}\n\n{prompt}"},
        ]
    elif not references:
        ask = prompt
    else:
        named = " ".join(f"{i + 1}. {label}." for i, (label, _) in enumerate(references))
        ask = [
            *(_image_part(data) for _, data in references),
            {"type": "text", "text": f"Reference pictures, in order: {named}\n\n{prompt}"},
        ]
    client = _client(config)
    try:
        interaction = await client.aio.interactions.create(
            model=settings.video_model,
            input=ask,
            response_format={
                "type": "video",
                "aspect_ratio": "9:16",
                "duration": f"{seconds}s",
                "resolution": resolution,
                "delivery": "uri",
            },
            timeout=float(TIMEOUT_SECONDS),
        )
        video = interaction.output_video
        if video is None or not video.uri:
            raise RuntimeError("The video service did not return a clip. Press Retry to try again.")
        input_tokens = _input_tokens(interaction)
        # The provider has accepted the job, so the seconds are paid
        # for from here on — even if preparing or downloading the
        # file then fails.
        try:
            data = await _download_video(client, video.uri)
        except Exception as exc:  # noqa: BLE001 — re-raised as the paid outcome
            message = (
                str(exc)
                if isinstance(exc, RuntimeError) and str(exc)
                else "The finished clip could not be downloaded. Press Retry to try again."
            )
            raise PaidButNotDelivered(message, input_tokens=input_tokens) from exc
    finally:
        await client.aio.aclose()
    return MediaResult(
        data=data,
        units=float(seconds),
        unit_kind=UnitKind.video_seconds,
        input_tokens=input_tokens,
    )


async def generate_image(
    prompt: str,
    *,
    references: Sequence[bytes] = (),
    settings: Settings,
    config: Config,
) -> MediaResult:
    """One vertical picture (PNG bytes): a thumbnail, a frame or an asset aspect.

    `references` are PNG bytes sent before the prompt so the new
    picture matches them (research §2). Every provider's picture is
    stored as PNG.
    """
    if settings.image_provider != "google":
        async with providers.client(
            settings.image_provider, practice=settings.practice_mode, config=config
        ) as http:
            made = await PROVIDERS[settings.image_provider].image(
                http, prompt, model=settings.image_model, references=references
            )
        return dataclasses.replace(made, data=await asyncio.to_thread(_to_png, made.data))
    if settings.practice_mode:
        data = await asyncio.to_thread(practice.image, prompt)
        return MediaResult(data=data, units=1.0, unit_kind=UnitKind.images)
    if not references:
        ask: str | list = prompt
    else:
        ask = [
            *(_image_part(ref) for ref in references),
            {"type": "text", "text": prompt},
        ]
    client = _client(config)
    try:
        interaction = await client.aio.interactions.create(
            model=settings.image_model,
            input=ask,
            # 1K is the size the price table charges per image; inline
            # base64 is the default — sending a delivery key is a 400.
            response_format={
                "type": "image",
                "aspect_ratio": "9:16",
                "image_size": "1K",
            },
            timeout=float(TIMEOUT_SECONDS),
        )
        image = interaction.output_image
        if image is None or not image.data:
            raise RuntimeError("The picture service did not return a picture. Press Retry to try again.")
        raw = base64.b64decode(image.data)
        input_tokens = _input_tokens(interaction)
    finally:
        await client.aio.aclose()
    data = await asyncio.to_thread(_to_png, raw)
    return MediaResult(data=data, units=1.0, unit_kind=UnitKind.images, input_tokens=input_tokens)
