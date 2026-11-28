"""OpenRouter: clips, pictures and speech (docs/research-providers.md §A1–A3).

Clips are an async job: submit, poll its `polling_url` until it ends, then download
`unsigned_urls[0]` with the key — both only on OpenRouter's own API (`providers.follow`).
A clip with an end frame first asks the public model catalog whether the model takes one.
From `completed` on, or once the wait ends, the clip counts as paid even if no file
arrives (`PaidButNotDelivered`). Pictures and speech answer at once. Pictures go out
as PNG data URLs. OpenRouter reports what each clip and picture cost (`usage.cost`);
speech carries no cost, so the price table is used for it.
"""

import base64
from collections.abc import Sequence

import httpx

from app import providers
from app.models import UnitKind
from app.providers import MediaResult, PaidButNotDelivered

_ENDED = {"completed", "failed", "cancelled", "expired"}
# Our sizes as OpenRouter writes them; it documents no 360p.
_RESOLUTIONS = {"720p": "720p", "1080p": "1080p", "4k": "4K"}
# Model id -> its `supported_frame_images` from the public catalog, kept for the
# process after the first real answer. None = not asked yet (tests reset it).
_catalog: dict | None = None


def _ok(response: httpx.Response) -> httpx.Response:
    return providers.ok("openrouter", response)


def _picture(data: bytes) -> dict:
    return {"type": "image_url", "image_url": {"url": providers.data_url(data)}}


def _cost(answer: dict) -> float | None:
    usage = answer.get("usage")
    cost = usage.get("cost") if isinstance(usage, dict) else None
    return float(cost) if isinstance(cost, int | float) else None


async def _fetch_catalog(http: httpx.AsyncClient) -> dict | None:
    """The catalog's frame positions per model, or None when the lookup failed."""
    try:
        # A small public list: a slow answer must not hold the clip up for minutes.
        response = await http.get("/videos/models", timeout=30)
        response.raise_for_status()
        models = response.json()["data"]
        if not isinstance(models, list) or not models:
            return None  # a failure: kept, an empty catalog would skip every later lookup
        return {m["id"]: m.get("supported_frame_images") for m in models}
    except (httpx.HTTPError, ValueError, LookupError, TypeError):
        return None


async def _start_only(http: httpx.AsyncClient, model: str) -> bool:
    """True when the catalog lists this model's frame positions without a last frame.

    An unknown model, no list, or a failed lookup sends both frames, as before. A
    failure is not kept, so the next clip asks again. Practice always asks the
    fake and never keeps its answer, so the real and practice catalogs never mix.
    """
    global _catalog
    dry = providers.is_dry_run(http)
    catalog = None if dry else _catalog
    if catalog is None:
        catalog = await _fetch_catalog(http)
        if catalog is None:
            return False
        if not dry:
            _catalog = catalog
    positions = catalog.get(model)
    return isinstance(positions, list) and "last_frame" not in positions


async def clip(
    http: httpx.AsyncClient,
    prompt: str,
    seconds: int,
    *,
    model: str,
    resolution: str,
    frames: Sequence[bytes] = (),
    references: Sequence[tuple[str, bytes]] = (),
) -> MediaResult:
    """One clip. With frames it sends the frames only (OpenRouter ignores
    references next to frames); without, the references, named in the prompt."""
    size = _RESOLUTIONS.get(resolution)
    if size is None:
        raise RuntimeError(
            f"OpenRouter does not make {resolution} clips. Choose 720p or larger for this "
            "recipe, or another video provider in Advanced settings."
        )
    body = {
        "model": model,
        "prompt": prompt,
        "duration": seconds,
        "resolution": size,
        "aspect_ratio": "9:16",
        "generate_audio": True,
    }
    if frames:
        if len(frames) > 1 and await _start_only(http, model):
            frames = frames[:1]
        kinds = ("first_frame", "last_frame")
        body["frame_images"] = [
            {**_picture(data), "frame_type": kind} for data, kind in zip(frames, kinds)
        ]
    elif references:
        body["input_references"] = [_picture(data) for _, data in references]
        body["prompt"] = providers.name_references(references, prompt)
    job = _ok(await http.post("/videos", json=body)).json()
    polling_url = job["polling_url"]
    for _ in range(providers.MAX_POLLS):
        if job.get("status") in _ENDED:
            break
        await providers.pause(http)
        job = _ok(await providers.follow(http, "openrouter", polling_url)).json()
    status = job.get("status")
    if status not in _ENDED:
        raise providers.gave_up("openrouter")
    if status != "completed":
        reason = providers.said(job.get("error")) or f"the job was {status}"
        raise RuntimeError(f"OpenRouter could not make this clip: {reason}")
    # Finished, so the seconds are paid for from here on, even if the download fails.
    cost = _cost(job)
    try:
        data = _ok(await providers.follow(http, "openrouter", job["unsigned_urls"][0])).content
        if not data:
            raise RuntimeError("The clip file was empty.")
    except Exception as exc:  # noqa: BLE001 — re-raised as the paid outcome
        raise PaidButNotDelivered(
            "OpenRouter made the clip, but it could not be downloaded. Press Retry to try again.",
            cost_usd=cost,
        ) from exc
    return MediaResult(
        data=data, units=float(seconds), unit_kind=UnitKind.video_seconds, cost_usd=cost
    )


async def image(
    http: httpx.AsyncClient, prompt: str, *, model: str, references: Sequence[bytes] = ()
) -> MediaResult:
    """One 9:16 picture at 1K, the size the price table charges for."""
    body: dict = {"model": model, "prompt": prompt, "aspect_ratio": "9:16", "resolution": "1K"}
    if references:
        body["input_references"] = [_picture(data) for data in references]
    answer = _ok(await http.post("/images", json=body)).json()
    try:
        data = base64.b64decode(answer["data"][0]["b64_json"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise RuntimeError(
            "OpenRouter did not return a picture. Press Retry to try again."
        ) from None
    return MediaResult(data=data, units=1.0, unit_kind=UnitKind.images, cost_usd=_cost(answer))


async def speech(http: httpx.AsyncClient, text: str, *, model: str, voice: str) -> MediaResult:
    """The line as WAV (only Gemini voices make WAV there); `voice.speak` measures it."""
    body = {"model": model, "input": text, "voice": voice, "response_format": "wav"}
    response = _ok(await http.post("/audio/speech", json=body))
    return MediaResult(data=response.content, units=0.0, unit_kind=UnitKind.audio_seconds)
