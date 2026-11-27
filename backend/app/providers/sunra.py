"""Sunra: clips, pictures and speech through its job queue (docs/research-providers.md §B).

Every job is queued, polled until `COMPLETED`, then its result fetched and its file
downloaded. From a successful completion on, or once the wait ends, the job counts as
paid even if no file arrives (`PaidButNotDelivered`). Sunra takes input pictures as URLs
only and caps a JSON body at 100 KiB, so each picture is uploaded first. The key goes to
Sunra's API alone (`providers.follow` keeps the status and result links on it); uploads
and files sit at presigned or public URLs and get no `Authorization` header.
Each result's `units` is its cost in USD for these Gemini models.
# ponytail: field names follow the Gemini model schemas (Omni, Nano Banana, Gemini
# TTS); other Sunra models name their fields differently and are out of scope.
"""

from collections.abc import Callable, Sequence

import httpx

from app import providers
from app.models import UnitKind
from app.providers import MediaResult, PaidButNotDelivered

_WAITING = {"IN_QUEUE", "IN_PROGRESS"}


def _ok(response: httpx.Response) -> httpx.Response:
    return providers.ok("sunra", response)


async def _keyless(http: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
    """A request to an upload or file URL, which must never see the key."""
    request = http.build_request(method, url, **kwargs)
    request.headers.pop("Authorization", None)
    return await http.send(request)


async def _upload(http: httpx.AsyncClient, png: bytes) -> str:
    """Upload one picture to Sunra's storage; returns its file URL."""
    ticket = _ok(
        await http.post(
            "/v1/storage/upload/initiate",
            json={"file_name": "picture.png", "content_type": "image/png"},
        )
    ).json()
    put = await _keyless(
        http, "PUT", ticket["upload_url"], content=png, headers={"Content-Type": "image/png"}
    )
    if not put.is_success:
        raise RuntimeError("A picture could not be uploaded to Sunra. Press Retry to try again.")
    return ticket["file_url"]


async def _run(
    http: httpx.AsyncClient, path: str, body: dict, file_in: Callable[[dict], dict]
) -> tuple[bytes, float | None]:
    """Queue one job, wait for it and download its file (`file_in` finds it in the
    result); returns the file and the reported cost."""
    job = _ok(await http.post(f"/v1/queue/{path}", json=body)).json()
    for _ in range(providers.MAX_POLLS):
        state = _ok(await providers.follow(http, "sunra", job["status_url"])).json()
        if state.get("status") not in _WAITING:
            break
        await providers.pause(http)
    else:
        raise providers.gave_up("sunra")
    if state.get("status") != "COMPLETED" or state.get("success") is False:
        reason = providers.said(state.get("error")) or f"the job ended as {state.get('status')}"
        raise RuntimeError(f"Sunra could not finish this: {reason}")
    # Finished, so it is paid for from here on, even if the result or file never arrives.
    cost = None
    try:
        result = _ok(await providers.follow(http, "sunra", job["response_url"])).json()
        units = result.get("units")
        cost = float(units) if isinstance(units, int | float) else None
        response = await _keyless(http, "GET", file_in(result)["url"])
        if not response.is_success or not response.content:
            raise RuntimeError(f"HTTP {response.status_code}")
    except Exception as exc:  # noqa: BLE001 — re-raised as the paid outcome
        raise PaidButNotDelivered(
            "Sunra finished, but the file could not be fetched. Press Retry to try again.",
            cost_usd=cost,
        ) from exc
    return response.content, cost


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
    """One clip: from its frames (image-to-video has no reference field), else
    from its references, named in the prompt (reference-to-video, at most 6)."""
    body: dict = {
        "prompt": prompt,
        "aspect_ratio": "9:16",
        "duration": seconds,
        "resolution": resolution,
    }
    if frames:
        endpoint = "image-to-video"
        body["image"] = await _upload(http, frames[0])
        if len(frames) > 1:
            body["last_image"] = await _upload(http, frames[1])
    else:
        endpoint = "reference-to-video"
        references = references[:6]
        if references:
            body["image_urls"] = [await _upload(http, data) for _, data in references]
            body["prompt"] = providers.name_references(references, prompt)
    data, cost = await _run(http, f"{model}/{endpoint}", body, lambda result: result["video"])
    return MediaResult(
        data=data, units=float(seconds), unit_kind=UnitKind.video_seconds, cost_usd=cost
    )


async def image(
    http: httpx.AsyncClient, prompt: str, *, model: str, references: Sequence[bytes] = ()
) -> MediaResult:
    """One 9:16 picture at 1K: image-editing with references, else text-to-image."""
    body: dict = {"prompt": prompt, "aspect_ratio": "9:16", "resolution": "1K"}
    endpoint = "text-to-image"  # its schema is UNCONFIRMED (research §B2)
    if references:
        endpoint = "image-editing"
        body["images"] = [await _upload(http, data) for data in references]
    data, cost = await _run(
        http, f"{model}/{endpoint}", body, lambda result: result["images"][0]
    )
    return MediaResult(data=data, units=1.0, unit_kind=UnitKind.images, cost_usd=cost)


async def speech(http: httpx.AsyncClient, text: str, *, model: str, voice: str) -> MediaResult:
    """The line as a WAV file; `voice.speak` measures it."""
    data, cost = await _run(
        http, f"{model}/text-to-speech", {"text": text, "voice": voice},
        lambda result: result["audio"],
    )
    return MediaResult(data=data, units=0.0, unit_kind=UnitKind.audio_seconds, cost_usd=cost)
