"""The dry-run fake: each provider's documented API, answered on this laptop.

Practice mode sends the real provider requests here instead of the network
(docs/08-providers.md). Answers have the documented shapes, and every field the app
relies on is checked: anything wrong comes back as that provider's own error naming
what was wrong, so a mistake in the provider code fails a practice video instead of
passing silently. Every job answers "in progress" once, then done, so the poll loops
really run. Files are the free practice clip, picture and tone; any cost reported
here is ignored, since practice is recorded free.
"""

import asyncio
import base64
import json
import uuid

import httpx

from app import practice

KEY = "dry-run"  # the placeholder key of every dry run; never a real one
_PNG = b"\x89PNG\r\n\x1a\n"
_OPENROUTER = "https://openrouter.ai/api/v1"
_SUNRA = "https://api.sunra.ai"
_SUNRA_UPLOADS = "https://uploads.sunra.test"  # presigned PUT targets
_SUNRA_FILES = "https://assets.sunra.test"  # uploaded and finished files, public by URL


class Refused(Exception):
    """A request the real provider would refuse; the message says why."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def transport(provider: str) -> httpx.MockTransport:
    """A fresh fake for one client, with its own jobs and uploads."""
    answer, error = _FAKES[provider]
    state: dict = {"jobs": {}, "uploads": {}, "files": set(), "outputs": {}}

    async def handle(request: httpx.Request) -> httpx.Response:
        try:
            return await answer(request, state)
        except Refused as refused:
            return httpx.Response(refused.status, json=error(str(refused), refused.status))

    return httpx.MockTransport(handle)


# Checks shared by all three fakes.


def _auth(request: httpx.Request, scheme: str) -> None:
    if request.headers.get("authorization") != f"{scheme} {KEY}":
        raise Refused("Missing or wrong API key.", 401)


def _json(request: httpx.Request) -> dict:
    try:
        body = json.loads(request.content)
    except ValueError:
        raise Refused("The body is not JSON.") from None
    if not isinstance(body, dict):
        raise Refused("The body is not a JSON object.")
    return body


def _text(body: dict, field: str) -> str:
    value = body.get(field)
    if not isinstance(value, str) or not value.strip():
        raise Refused(f"`{field}` is required.")
    return value


def _one_of(body: dict, field: str, allowed: set[str]) -> None:
    if body.get(field) not in allowed:
        raise Refused(f"`{field}` must be one of {sorted(allowed)}, not {body.get(field)!r}.")


def _seconds(body: dict, longest: int = 15) -> int:
    value = body.get("duration")
    if type(value) is not int or not 3 <= value <= longest:
        raise Refused(f"`duration` must be whole seconds from 3 to {longest}, not {value!r}.")
    return value


def _png_data_url(value: object, field: str) -> None:
    prefix = "data:image/png;base64,"
    if not isinstance(value, str) or not value.startswith(prefix):
        raise Refused(f"`{field}` must be a {prefix}… URL.")
    try:
        picture = base64.b64decode(value[len(prefix):], validate=True)
    except ValueError:
        raise Refused(f"`{field}` is not valid base64.") from None
    if not picture.startswith(_PNG):
        raise Refused(f"`{field}` is not a PNG picture.")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


async def _speech(body: dict) -> httpx.Response:
    """OpenRouter's and OpenAI's /audio/speech: the answer body is the WAV itself."""
    _text(body, "model")
    line = _text(body, "input")
    _text(body, "voice")
    _one_of(body, "response_format", {"wav"})
    wav = await asyncio.to_thread(practice.tone, practice.spoken_seconds(line))
    return httpx.Response(200, content=wav, headers={"content-type": "audio/wav"})


# OpenRouter (research §A1–A3).

# A few entries of the public `GET /videos/models` (research §A1, 2026-11-28).
_OPENROUTER_MODELS = [
    {"id": "google/gemini-omni-1.2-flash", "supported_frame_images": ["first_frame", "last_frame"],
     "generate_audio": True},
    {"id": "google/veo-3.1-fast", "supported_frame_images": ["first_frame", "last_frame"],
     "generate_audio": True},
    {"id": "runway/gen-4.5", "supported_frame_images": ["first_frame"], "generate_audio": False},
]
_START_ONLY = {m["id"] for m in _OPENROUTER_MODELS if m["supported_frame_images"] == ["first_frame"]}


def _openrouter_picture(entry: object, field: str) -> None:
    if not (isinstance(entry, dict) and entry.get("type") == "image_url"
            and isinstance(entry.get("image_url"), dict)):
        raise Refused(
            f'`{field}` must look like {{"type": "image_url", "image_url": {{"url": …}}}}.'
        )
    _png_data_url(entry["image_url"].get("url"), f"{field}.image_url.url")


def _openrouter_submit(body: dict, state: dict) -> httpx.Response:
    _text(body, "model")
    prompt = _text(body, "prompt")
    _one_of(body, "aspect_ratio", {"9:16"})
    _one_of(body, "resolution", {"480p", "720p", "1080p", "4K"})
    seconds = _seconds(body)
    if body.get("generate_audio") is not True:
        raise Refused("`generate_audio` must be true: every clip needs its sound.")
    frames = body.get("frame_images") or []
    kinds = [frame.get("frame_type") for frame in frames if isinstance(frame, dict)]
    if frames and kinds not in (["first_frame"], ["first_frame", "last_frame"]):
        raise Refused("`frame_images` must be a first_frame, then at most a last_frame.")
    if "last_frame" in kinds and body["model"] in _START_ONLY:
        raise Refused(f"`{body['model']}` takes a first_frame only, not a last_frame.")
    for field in ("frame_images", "input_references"):
        for i, entry in enumerate(body.get(field) or []):
            _openrouter_picture(entry, f"{field}[{i}]")
    job_id = uuid.uuid4().hex
    state["jobs"][job_id] = {"prompt": prompt, "seconds": seconds, "polls": 0}
    return httpx.Response(202, json={
        "id": job_id, "polling_url": f"{_OPENROUTER}/videos/{job_id}", "status": "pending"})


def _openrouter_poll(job_id: str, job: dict) -> httpx.Response:
    job["polls"] += 1
    if job["polls"] == 1:
        return httpx.Response(200, json={"id": job_id, "status": "in_progress"})
    job["done"] = True
    return httpx.Response(200, json={
        "id": job_id, "status": "completed",
        "unsigned_urls": [f"{_OPENROUTER}/videos/{job_id}/content?index=0"],
        "usage": {"cost": round(0.07 * job["seconds"], 4), "is_byok": False}})


async def _openrouter_image(body: dict) -> httpx.Response:
    _text(body, "model")
    prompt = _text(body, "prompt")
    _one_of(body, "aspect_ratio", {"9:16"})
    _one_of(body, "resolution", {"512", "768", "1K", "1.5K", "2K", "4K", "8K"})
    for i, entry in enumerate(body.get("input_references") or []):
        _openrouter_picture(entry, f"input_references[{i}]")
    picture = await asyncio.to_thread(practice.image, prompt)
    return httpx.Response(200, json={
        "created": 0, "data": [{"b64_json": _b64(picture), "media_type": "image/png"}],
        "usage": {"cost": 0.0336, "is_byok": False}})


async def _openrouter(request: httpx.Request, state: dict) -> httpx.Response:
    _auth(request, "Bearer")
    method, url = request.method, str(request.url)
    if (method, url) == ("POST", f"{_OPENROUTER}/videos"):
        return _openrouter_submit(_json(request), state)
    if (method, url) == ("POST", f"{_OPENROUTER}/images"):
        return await _openrouter_image(_json(request))
    if (method, url) == ("POST", f"{_OPENROUTER}/audio/speech"):
        return await _speech(_json(request))
    if (method, url) == ("GET", f"{_OPENROUTER}/videos/models"):
        return httpx.Response(200, json={"data": _OPENROUTER_MODELS})
    if method == "GET" and url.startswith(f"{_OPENROUTER}/videos/"):
        job_id, _, rest = request.url.path.removeprefix("/api/v1/videos/").partition("/")
        job = state["jobs"].get(job_id)
        if job is not None and rest == "":
            return _openrouter_poll(job_id, job)
        if job is not None and rest == "content" and job.get("done"):
            clip = await asyncio.to_thread(practice.clip, job["prompt"], job["seconds"])
            return httpx.Response(200, content=clip, headers={"content-type": "video/mp4"})
    raise Refused(f"Nothing here: {method} {url}", 404)


# Sunra (research §B): uploads first, then queued jobs.


def _sunra_uploaded(value: object, field: str, state: dict) -> None:
    if not isinstance(value, str) or value not in state["files"]:
        raise Refused(f"`{field}` must be a file_url from an upload made first.")


def _sunra_submit(route: str, body: dict, state: dict) -> httpx.Response:
    model, _, endpoint = route.rpartition("/")
    if model.count("/") != 1:
        raise Refused(f"Nothing here: /v1/queue/{route}", 404)
    if endpoint in ("image-to-video", "reference-to-video"):
        job = {"kind": "video", "prompt": _text(body, "prompt")}
        _one_of(body, "aspect_ratio", {"9:16"})
        _one_of(body, "resolution", {"360p", "720p", "1080p", "4k"})
        if endpoint == "image-to-video":
            _sunra_uploaded(body.get("image"), "image", state)
            if "last_image" in body:
                _sunra_uploaded(body["last_image"], "last_image", state)
            job["seconds"] = _seconds(body, 10 if "last_image" in body else 15)
        else:
            urls = body.get("image_urls", [])
            if not isinstance(urls, list) or len(urls) > 6:
                raise Refused("`image_urls` takes a list of at most 6 pictures.")
            for url in urls:
                _sunra_uploaded(url, "image_urls", state)
            job["seconds"] = _seconds(body)
    elif endpoint in ("text-to-image", "image-editing"):
        job = {"kind": "image", "prompt": _text(body, "prompt")}
        _one_of(body, "aspect_ratio", {"9:16"})
        _one_of(body, "resolution", {"1K", "2K", "4K"})
        images = body.get("images")
        if endpoint == "text-to-image" and images is not None:
            raise Refused("text-to-image takes no `images`; use image-editing.")
        if endpoint == "image-editing":
            if not isinstance(images, list) or not 1 <= len(images) <= 14:
                raise Refused("`images` must hold 1 to 14 pictures.")
            for url in images:
                _sunra_uploaded(url, "images", state)
    elif endpoint == "text-to-speech":
        job = {"kind": "speech", "line": _text(body, "text")}
        _text(body, "voice")
    else:
        raise Refused(f"Nothing here: /v1/queue/{route}", 404)
    request_id = uuid.uuid4().hex
    state["jobs"][request_id] = {**job, "polls": 0}
    base = f"{_SUNRA}/v1/queue/requests/{request_id}"
    return httpx.Response(200, json={"request_id": request_id, "status_url": f"{base}/status",
                                     "response_url": base, "cancel_url": f"{base}/cancel"})


def _sunra_status(job: dict) -> httpx.Response:
    job["polls"] += 1
    if job["polls"] == 1:
        return httpx.Response(200, json={"status": "IN_PROGRESS"})
    job["done"] = True
    return httpx.Response(200, json={"status": "COMPLETED", "success": True, "error": None})


def _sunra_result(request_id: str, job: dict, state: dict) -> httpx.Response:
    if not job.get("done"):
        raise Refused("This job has not finished yet.")
    kind = job["kind"]
    ext, content_type = {"video": ("mp4", "video/mp4"), "image": ("png", "image/png"),
                         "speech": ("wav", "audio/wav")}[kind]
    url = f"{_SUNRA_FILES}/out/{request_id}.{ext}"
    state["outputs"][url] = job
    file = {"url": url, "content_type": content_type, "file_name": f"{request_id}.{ext}",
            "file_size": 0}
    if kind == "video":
        return httpx.Response(200, json={"video": file, "output_video_dur": job["seconds"],
                                         "units": round(0.07 * job["seconds"], 4)})
    if kind == "image":
        return httpx.Response(200, json={"images": [file]})
    return httpx.Response(200, json={"audio": file, "units": 0.002})


async def _sunra_file(job: dict) -> httpx.Response:
    if job["kind"] == "video":
        data = await asyncio.to_thread(practice.clip, job["prompt"], job["seconds"])
    elif job["kind"] == "image":
        data = await asyncio.to_thread(practice.image, job["prompt"])
    else:
        data = await asyncio.to_thread(practice.tone, practice.spoken_seconds(job["line"]))
    return httpx.Response(200, content=data)


async def _sunra(request: httpx.Request, state: dict) -> httpx.Response:
    method, url, path = request.method, str(request.url), request.url.path
    if url.startswith(f"{_SUNRA}/"):
        _auth(request, "Key")
        if method == "POST" and len(request.content) > 100 * 1024:
            raise Refused(
                "The JSON body is over Sunra's 100 KiB limit; upload pictures first.", 413
            )
    elif "authorization" in request.headers:
        raise Refused("Uploads and files take no key; it goes to Sunra's API only.", 403)
    if (method, url) == ("POST", f"{_SUNRA}/v1/storage/upload/initiate"):
        body = _json(request)
        _text(body, "file_name")
        _one_of(body, "content_type", {"image/png"})
        token = uuid.uuid4().hex
        upload_url, file_url = f"{_SUNRA_UPLOADS}/{token}", f"{_SUNRA_FILES}/uploads/{token}.png"
        state["uploads"][upload_url] = file_url
        return httpx.Response(200, json={"upload_url": upload_url, "file_url": file_url})
    if method == "PUT" and url in state["uploads"]:
        if request.headers.get("content-type") != "image/png":
            raise Refused("The upload's Content-Type must be the image/png it was started with.")
        if not request.content.startswith(_PNG):
            raise Refused("The upload is not a PNG picture.")
        state["files"].add(state["uploads"].pop(url))
        return httpx.Response(200)
    if method == "POST" and url.startswith(f"{_SUNRA}/v1/queue/"):
        return _sunra_submit(path.removeprefix("/v1/queue/"), _json(request), state)
    if method == "GET" and url.startswith(f"{_SUNRA}/v1/queue/requests/"):
        request_id, _, rest = path.removeprefix("/v1/queue/requests/").partition("/")
        job = state["jobs"].get(request_id)
        if job is not None and rest == "status":
            return _sunra_status(job)
        if job is not None and rest == "":
            return _sunra_result(request_id, job, state)
    if method == "GET" and url in state["outputs"]:
        return await _sunra_file(state["outputs"][url])
    raise Refused(f"Nothing here: {method} {url}", 404)


# OpenAI-compatible (research §C1–C3); the base URL is the user's, so paths match by ending.


async def _openai(request: httpx.Request, state: dict) -> httpx.Response:
    _auth(request, "Bearer")
    method, path = request.method, request.url.path
    if method == "POST" and path.endswith("/audio/speech"):
        return await _speech(_json(request))
    if method == "POST" and path.endswith(("/images/generations", "/images/edits")):
        body = _json(request)
        _text(body, "model")
        prompt = _text(body, "prompt")
        _one_of(body, "size", {"1152x2048"})
        _one_of(body, "quality", {"high"})  # the quality the price table charges for
        images = body.get("images")
        if path.endswith("/images/generations") and images is not None:
            raise Refused("`images` belongs to /images/edits.")
        if path.endswith("/images/edits"):
            if not isinstance(images, list) or not 1 <= len(images) <= 16:
                raise Refused("`images` must hold 1 to 16 pictures.")
            for i, entry in enumerate(images):
                if not isinstance(entry, dict) or set(entry) != {"image_url"}:
                    raise Refused(f'`images[{i}]` must look like {{"image_url": …}}.')
                _png_data_url(entry["image_url"], f"images[{i}].image_url")
        picture = await asyncio.to_thread(practice.image, prompt)
        return httpx.Response(200, json={
            "created": 0, "data": [{"b64_json": _b64(picture)}],
            "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}})
    raise Refused(f"Nothing here: {method} {request.url}", 404)


_FAKES = {
    "openrouter": (_openrouter, lambda message, status: {
        "error": {"code": status, "message": message}}),
    "sunra": (_sunra, lambda message, status: {
        "error": {"type": "invalid_request", "code": "invalid_input", "message": message}}),
    "openai": (_openai, lambda message, status: {
        "error": {"message": message, "type": "invalid_request_error", "param": None,
                  "code": None}}),
}
_FAKES["openai_compatible"] = _FAKES["openai"]  # your own server speaks OpenAI's API
