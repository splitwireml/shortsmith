"""P1: clips, pictures and speech from OpenRouter, Sunra and OpenAI (docs/08-providers.md).

No network, no money. Practice mode runs the real provider code against the app's own fake,
`app.providers.dry_run`, which these tests wrap to record every request and answer. Practice off
uses a key from the test config and a stand-in for the provider behind httpx.
Interface choices where the contract ("Manager decisions -> P1") is silent:
- Recording: `dry_run.transport(provider)` is replaced by a wrapper that forwards each request
  to the real fake's `handle_async_request`, so any httpx async transport works there.
- Practice off with a key is an `httpx.AsyncClient` on httpx's default transport, so a test
  stands in for the provider by patching `httpx.AsyncHTTPTransport.handle_async_request`; the
  same patch, in practice mode, proves nothing leaves the laptop. The poll loop waits through
  `asyncio.sleep` (called via the module), which real-mode tests make instant.
- Provider refusals are `RuntimeError` with a one-line message, like every other plain error.
- Pictures go out as `data:image/png;base64,<bytes>`. Entries: OpenRouter
  `{"type":"image_url","image_url":{"url":…}}` (+ `frame_type` for frames), OpenAI edits
  `{"image_url": …}`. OpenRouter pictures ask `resolution:"1K"`.
- Sunra: an upload's `initiate` answer is `{upload_url, file_url}`; the PUT and every file
  download carry no `Authorization`; references keep their order in `image_urls` / `images`.
- In practice the fake's tone lasts words / 2.5 seconds, measured by `voice.wav_seconds`.
- OpenRouter's 360p refusal names "360p". A lost download stays lost however often it is tried.
"""

import asyncio
import base64
import json
import struct
import zlib
from dataclasses import dataclass

import httpx
import pytest
from pytest import approx

from app import media, voice
from app.models import Settings, UnitKind
from conftest import make_config
from test_assets import two_second_wav

OPENROUTER = "https://openrouter.ai/api/v1"
SUNRA = "https://api.sunra.ai"
OPENAI = "https://api.openai.com/v1"  # OpenAI itself, whatever OPENAI_BASE_URL says (M1)
OPENAI_BASE = "https://compat.example.test/v1"  # your own server, from the old OPENAI_BASE_URL
KEYS = {
    "openrouter_api_key": "sk-or-test-key-must-never-be-sent",
    "sunra_api_key": "sunra-test-key-must-never-be-sent",
    "openai_api_key": "sk-openai-test-key-must-never-be-sent",
}
GOOGLE_IDS = {  # the same Gemini models through OpenRouter or Sunra
    "video_model": "google/gemini-omni-1.2-flash",
    "image_model": "google/gemini-nano-banana-2.1",
    "voice_model": "google/gemini-3.8-flash-tts",
}
OPENAI_IDS = {"image_model": "gpt-image-2.6-sunburst", "voice_model": "gpt-4o-mini-tts"}
LINE = "Five words are spoken here."  # 5 words: a 2 s practice tone


@pytest.fixture
def config(tmp_path):
    """Every provider key present: practice mode must still use the fake."""
    return make_config(tmp_path, openai_base_url=OPENAI_BASE, **KEYS)


def png(shade: int) -> bytes:
    """A distinct 1x1 grey PNG per shade."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes([0, shade]))) + chunk(b"IEND", b""))


def data_url(picture: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(picture).decode()


def ref(picture: bytes) -> dict:
    return {"type": "image_url", "image_url": {"url": data_url(picture)}}


def is_png(data: bytes) -> bool:
    return data.startswith(b"\x89PNG\r\n\x1a\n")


def is_mp4(data: bytes) -> bool:
    return data[4:8] == b"ftyp"


def is_wav(data: bytes) -> bool:
    return data[:4] == b"RIFF" and data[8:12] == b"WAVE"


@dataclass
class Sent:
    provider: str
    method: str
    url: str
    headers: httpx.Headers
    body: bytes
    answer: httpx.Response

    @property
    def json(self):
        try:
            return json.loads(self.body)
        except ValueError:
            return None

    @property
    def answer_json(self):
        try:
            return self.answer.json()
        except ValueError:
            return None


def record_dry_runs(monkeypatch) -> list[Sent]:
    """Every request the dry-run fake answers, in order; a real network request fails the test."""
    from app.providers import dry_run

    sent: list[Sent] = []
    real = dry_run.transport

    def transport(provider):
        inner = real(provider)

        async def handle(request: httpx.Request) -> httpx.Response:
            answer = await inner.handle_async_request(request)
            await answer.aread()
            sent.append(Sent(provider, request.method, str(request.url), request.headers,
                             request.content, answer))
            return answer

        return httpx.MockTransport(handle)

    async def leak(self, request):
        sent.append(Sent("NETWORK", request.method, str(request.url), request.headers, b"",
                         httpx.Response(599)))
        raise AssertionError(f"Practice mode reached the network: {request.url}")

    monkeypatch.setattr(dry_run, "transport", transport)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", leak)
    return sent


def fake_network(monkeypatch, answer) -> list[httpx.Request]:
    """Practice off: `answer(request)` stands in for the provider; polls do not wait."""
    sent: list[httpx.Request] = []

    async def handle(self, request):
        if request.url.host.endswith("googleapis.com"):
            raise AssertionError(f"This call went to Google, not the chosen provider: {request.url}")
        await request.aread()
        sent.append(request)
        return answer(request)

    real_sleep = asyncio.sleep

    async def no_wait(delay, result=None):
        return await real_sleep(0, result)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    return sent


def assert_only_the_fake(sent: list[Sent], provider: str, auth: str | None) -> None:
    assert sent and {s.provider for s in sent} == {provider}, [s.url for s in sent]
    for s in sent:
        for key in KEYS.values():
            assert all(key not in value for value in s.headers.values()), s.url
            assert key.encode() not in s.body, s.url
    if auth is not None:
        assert {s.headers.get("authorization") for s in sent} == {auth}


def posts(sent: list[Sent], url: str) -> list[Sent]:
    return [s for s in sent if s.method == "POST" and s.url == url]


def statuses(sent: list[Sent]) -> list[str]:
    return [s.answer_json["status"] for s in sent
            if s.method == "GET" and isinstance(s.answer_json, dict) and "status" in s.answer_json]


def sunra_uploads(sent: list[Sent]) -> dict[str, bytes]:
    """file_url -> the bytes PUT to its upload_url, checking each upload's shape."""
    uploads = {}
    for s in posts(sent, f"{SUNRA}/v1/storage/upload/initiate"):
        assert s.json["content_type"] == "image/png" and s.json["file_name"], s.json
        [put] = [p for p in sent if p.method == "PUT" and p.url == s.answer_json["upload_url"]]
        assert put.headers.get("content-type") == "image/png"
        assert "authorization" not in put.headers  # the key goes to Sunra's API only
        assert sent.index(s) < sent.index(put)
        uploads[s.answer_json["file_url"]] = put.body
    return uploads


def run(coro):
    return asyncio.run(coro)


def test_openrouter_in_practice_sends_the_documented_requests_and_answers_free_files(
    config, monkeypatch
):
    sent = record_dry_runs(monkeypatch)
    settings = Settings(practice_mode=True, video_provider="openrouter",
                        image_provider="openrouter", voice_provider="openrouter", **GOOGLE_IDS)
    start, end, face = png(10), png(20), png(30)

    # A clip with frames sends the frames only, as first and last frame.
    clip = run(media.generate_clip("CLIP-A: a fox opens a book.", 4, resolution="720p",
                                   settings=settings, config=config, frames=(start, end),
                                   references=[("Mira", face)]))
    assert is_mp4(clip.data) and (clip.units, clip.unit_kind) == (4.0, UnitKind.video_seconds)
    [submit] = posts(sent, f"{OPENROUTER}/videos")
    body = submit.json
    assert body["model"] == "google/gemini-omni-1.2-flash"
    assert "CLIP-A: a fox opens a book." in body["prompt"]
    assert (body["duration"], body["resolution"], body["aspect_ratio"], body["generate_audio"]) == (
        4, "720p", "9:16", True)
    assert body["frame_images"] == [{**ref(start), "frame_type": "first_frame"},
                                    {**ref(end), "frame_type": "last_frame"}]
    assert not body.get("input_references")
    polled = statuses(sent)
    assert polled[0] in ("pending", "in_progress") and polled[-1] == "completed", polled
    assert sent[-1].method == "GET" and is_mp4(sent[-1].answer.content)  # the download

    # Without frames the references go along, named in the prompt; our 4k is OpenRouter's 4K.
    labels = ("Mira — how they look", "This video's thumbnail, for the overall look")
    run(media.generate_clip("CLIP-B", 5, resolution="4k", settings=settings, config=config,
                            references=[(labels[0], face), (labels[1], start)]))
    body = posts(sent, f"{OPENROUTER}/videos")[1].json
    assert (body["resolution"], body["duration"]) == ("4K", 5)
    assert body["input_references"] == [ref(face), ref(start)]
    assert not body.get("frame_images")
    assert "CLIP-B" in body["prompt"]
    assert f"1. {labels[0]}" in body["prompt"] and f"2. {labels[1]}" in body["prompt"]

    with pytest.raises(RuntimeError, match="360p"):  # not offered there, said plainly
        run(media.generate_clip("CLIP-C", 3, resolution="360p", settings=settings, config=config))

    picture = run(media.generate_image("PIC-A", settings=settings, config=config))
    assert is_png(picture.data) and (picture.units, picture.unit_kind) == (1.0, UnitKind.images)
    run(media.generate_image("PIC-B", references=[face, start], settings=settings, config=config))
    plain, with_refs = (s.json for s in posts(sent, f"{OPENROUTER}/images"))
    assert (plain["model"], plain["prompt"], plain["aspect_ratio"], plain["resolution"]) == (
        "google/gemini-nano-banana-2.1", "PIC-A", "9:16", "1K")
    assert not plain.get("input_references")
    assert with_refs["input_references"] == [ref(face), ref(start)]

    said = run(voice.speak(LINE, "Kore", settings=settings, config=config))
    assert is_wav(said.data) and said.unit_kind == UnitKind.audio_seconds
    assert said.units == approx(2.0, abs=0.1)
    [speech] = posts(sent, f"{OPENROUTER}/audio/speech")
    assert {k: speech.json.get(k) for k in ("model", "input", "voice", "response_format")} == {
        "model": "google/gemini-3.8-flash-tts", "input": LINE, "voice": "Kore",
        "response_format": "wav"}
    assert_only_the_fake(sent, "openrouter", "Bearer dry-run")


def test_sunra_in_practice_uploads_every_picture_first_then_queues_and_polls_each_job(
    config, monkeypatch
):
    sent = record_dry_runs(monkeypatch)
    settings = Settings(practice_mode=True, video_provider="sunra", image_provider="sunra",
                        voice_provider="sunra", **GOOGLE_IDS)
    start, end, face, thumb = png(10), png(20), png(30), png(40)
    queue = f"{SUNRA}/v1/queue/google"

    clip = run(media.generate_clip("CLIP-A: a fox opens a book.", 6, resolution="1080p",
                                   settings=settings, config=config, frames=(start, end),
                                   references=[("Mira", face)]))
    assert is_mp4(clip.data) and (clip.units, clip.unit_kind) == (6.0, UnitKind.video_seconds)
    uploads = sunra_uploads(sent)
    [submit] = posts(sent, f"{queue}/gemini-omni-1.2-flash/image-to-video")
    body = submit.json
    assert (uploads[body["image"]], uploads[body["last_image"]]) == (start, end)
    assert face not in uploads.values()  # with frames, frames only
    assert (body["aspect_ratio"], body["duration"], body["resolution"]) == ("9:16", 6, "1080p")
    assert "CLIP-A: a fox opens a book." in body["prompt"]
    assert all(sent.index(p) < sent.index(submit) for p in sent if p.method == "PUT")
    polled = statuses(sent)
    assert polled[0] in ("IN_QUEUE", "IN_PROGRESS") and polled[-1] == "COMPLETED", polled

    labels = ("Mira — how they look", "This video's thumbnail, for the overall look")
    run(media.generate_clip("CLIP-B", 5, resolution="360p", settings=settings, config=config,
                            references=[(labels[0], face), (labels[1], thumb)]))
    uploads = sunra_uploads(sent)
    [submit] = posts(sent, f"{queue}/gemini-omni-1.2-flash/reference-to-video")
    body = submit.json
    assert [uploads[url] for url in body["image_urls"]] == [face, thumb]
    assert (body["aspect_ratio"], body["duration"], body["resolution"]) == ("9:16", 5, "360p")
    assert "CLIP-B" in body["prompt"]
    assert f"1. {labels[0]}" in body["prompt"] and f"2. {labels[1]}" in body["prompt"]

    picture = run(media.generate_image("PIC-A", settings=settings, config=config))
    edited = run(media.generate_image("PIC-B", references=[face, thumb], settings=settings,
                                      config=config))
    assert is_png(picture.data) and is_png(edited.data) and edited.units == 1.0
    [plain] = posts(sent, f"{queue}/gemini-nano-banana-2.1/text-to-image")
    [editing] = posts(sent, f"{queue}/gemini-nano-banana-2.1/image-editing")
    assert (plain.json["prompt"], plain.json["aspect_ratio"]) == ("PIC-A", "9:16")
    assert "images" not in plain.json
    uploads = sunra_uploads(sent)
    assert [uploads[url] for url in editing.json["images"]] == [face, thumb]
    assert (editing.json["prompt"], editing.json["aspect_ratio"]) == ("PIC-B", "9:16")

    said = run(voice.speak(LINE, "Kore", settings=settings, config=config))
    assert is_wav(said.data) and said.units == approx(2.0, abs=0.1)
    [speech] = posts(sent, f"{queue}/gemini-3.8-flash-tts/text-to-speech")
    assert (speech.json["text"], speech.json["voice"]) == (LINE, "Kore")

    # The key goes to the API only: never with an upload or a file download.
    api_urls = {s.url for s in sent if s.method == "POST"}
    for s in sent:
        if isinstance(s.answer_json, dict) and "request_id" in s.answer_json:
            api_urls |= {s.answer_json["status_url"], s.answer_json["response_url"]}
    for s in sent:
        expected = "Key dry-run" if s.url in api_urls else None
        assert s.headers.get("authorization") == expected, (s.method, s.url)
        if s.method == "POST":
            assert len(s.body) < 100 * 1024  # Sunra's JSON limit
    assert_only_the_fake(sent, "sunra", auth=None)


# M1 (docs/15): OpenAI is always OpenAI; the config's custom OPENAI_BASE_URL is your own server.
@pytest.mark.parametrize(("provider", "base"), [
    ("openai", OPENAI), ("openai_compatible", OPENAI_BASE)])
def test_openai_and_your_own_server_in_practice_each_use_their_own_address(
    config, monkeypatch, provider, base
):
    sent = record_dry_runs(monkeypatch)
    settings = Settings(practice_mode=True, image_provider=provider, voice_provider=provider,
                        **OPENAI_IDS)
    face = png(30)

    picture = run(media.generate_image("PIC-A", settings=settings, config=config))
    edited = run(media.generate_image("PIC-B", references=[face], settings=settings,
                                      config=config))
    assert is_png(picture.data) and is_png(edited.data)
    [plain] = posts(sent, f"{base}/images/generations")
    assert (plain.json["model"], plain.json["prompt"], plain.json["size"]) == (
        "gpt-image-2.6-sunburst", "PIC-A", "1152x2048")
    [editing] = posts(sent, f"{base}/images/edits")
    assert (editing.json["model"], editing.json["prompt"]) == ("gpt-image-2.6-sunburst", "PIC-B")
    assert editing.json["images"] == [{"image_url": data_url(face)}]

    said = run(voice.speak(LINE, "alloy", settings=settings, config=config))
    assert is_wav(said.data) and said.units == approx(2.0, abs=0.1)
    [speech] = posts(sent, f"{base}/audio/speech")
    assert {k: speech.json.get(k) for k in ("model", "input", "voice", "response_format")} == {
        "model": "gpt-4o-mini-tts", "input": LINE, "voice": "alloy", "response_format": "wav"}
    assert all(s.url.startswith(f"{base}/") for s in sent), [s.url for s in sent]
    assert_only_the_fake(sent, sent[0].provider, "Bearer dry-run")  # whichever fake answers it


@pytest.mark.parametrize("server_key", ["", "own-server-test-key"])
def test_your_own_server_speaks_without_ever_seeing_the_openai_key(
    tmp_path, monkeypatch, server_key
):
    config = make_config(tmp_path, openai_compatible_base_url=OPENAI_BASE,
                         openai_compatible_api_key=server_key, **KEYS)
    sent = fake_network(monkeypatch, lambda request: httpx.Response(
        200, content=two_second_wav(), headers={"content-type": "audio/wav"}))
    settings = Settings(practice_mode=False, voice_provider="openai_compatible",
                        voice_model="kokoro")  # many local servers need no key at all

    said = run(voice.speak(LINE, "alloy", settings=settings, config=config))
    assert is_wav(said.data)
    [request] = sent
    assert str(request.url) == f"{OPENAI_BASE}/audio/speech"
    assert all(KEYS["openai_api_key"] not in value for value in request.headers.values())
    if server_key:
        assert request.headers["authorization"] == f"Bearer {server_key}"


def test_without_practice_mode_a_missing_key_stops_before_any_request(tmp_path, monkeypatch):
    config = make_config(tmp_path)  # no provider keys
    sent = record_dry_runs(monkeypatch)

    def real(**fields) -> Settings:
        return Settings(practice_mode=False, **GOOGLE_IDS, **fields)

    with pytest.raises(RuntimeError) as refused:
        run(media.generate_clip("CLIP", 3, resolution="720p", config=config,
                                settings=real(video_provider="openrouter")))
    assert str(refused.value) == (  # K1: keys are pasted in Settings, no restart
        "No OpenRouter key was found. Add it in Settings, under API keys, "
        "or turn practice mode on to try it for free.")
    with pytest.raises(RuntimeError, match="Settings, under API keys") as refused:
        run(media.generate_image("PIC", config=config, settings=real(image_provider="sunra")))
    assert "practice mode" in str(refused.value)
    with pytest.raises(RuntimeError, match="No OpenAI key was found. Add it in Settings"):
        run(voice.speak(LINE, "alloy", config=config,
                        settings=Settings(practice_mode=False, voice_provider="openai",
                                          **OPENAI_IDS)))
    assert sent == []


def openrouter_video_job(outcome: dict):
    """OpenRouter's video job: busy once, then `outcome["poll"]`; the file answers `outcome["file"]`."""
    polls: list[int] = []
    job = f"{OPENROUTER}/videos/job-1"

    def answer(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if (request.method, url) == ("POST", f"{OPENROUTER}/videos"):
            return httpx.Response(202, json={"id": "job-1", "polling_url": job, "status": "pending"})
        if url == job:
            polls.append(1)
            if len(polls) == 1:
                return httpx.Response(200, json={"id": "job-1", "status": "in_progress"})
            if outcome["poll"] == "failed":
                return httpx.Response(200, json={
                    "id": "job-1", "status": "failed",
                    "error": "The prompt was refused by the safety filter."})
            return httpx.Response(200, json={
                "id": "job-1", "status": "completed", "unsigned_urls": [f"{job}/content?index=0"],
                "usage": {"cost": 0.42, "is_byok": False}})
        if url == f"{job}/content?index=0" and outcome["file"] == 200:
            return httpx.Response(200, content=b"REAL-MP4", headers={"content-type": "video/mp4"})
        return httpx.Response(500, json={"error": {"code": 500, "message": "Storage hiccup."}})

    return answer, polls


def test_a_real_openrouter_clip_uses_the_key_reports_its_cost_and_its_failures(
    config, monkeypatch
):
    settings = Settings(practice_mode=False, video_provider="openrouter", **GOOGLE_IDS)

    def make(poll: str, file: int):
        answer, polls = openrouter_video_job({"poll": poll, "file": file})
        sent = fake_network(monkeypatch, answer)
        return sent, polls, media.generate_clip("CLIP", 3, resolution="720p", settings=settings,
                                                config=config)

    sent, polls, call = make("completed", 200)
    clip = run(call)
    assert (clip.data, clip.units, clip.unit_kind) == (b"REAL-MP4", 3.0, UnitKind.video_seconds)
    assert clip.cost_usd == approx(0.42)  # OpenRouter's own figure
    assert len(polls) == 2
    assert all(str(r.url).startswith(f"{OPENROUTER}/") for r in sent)
    assert {r.headers["authorization"] for r in sent} == {f"Bearer {KEYS['openrouter_api_key']}"}

    _, _, call = make("failed", 200)
    with pytest.raises(RuntimeError, match="safety filter") as failed:
        run(call)
    assert not isinstance(failed.value, media.PaidButNotDelivered)

    _, _, call = make("completed", 500)
    with pytest.raises(media.PaidButNotDelivered) as lost:
        run(call)
    assert lost.value.cost_usd == approx(0.42)


def sunra_speech_job(outcome: dict):
    """Sunra's speech job: done at once, `outcome["job"]` ok|failed; the file answers `outcome["file"]`."""
    status = f"{SUNRA}/v1/queue/requests/req-1/status"
    result = f"{SUNRA}/v1/queue/requests/req-1"
    audio = "https://assets.sunra.test/out/req-1.wav"
    flagged = {"code": "unsafe_content", "message": "The text was flagged as unsafe.",
               "retryable": False}

    def answer(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "POST" and url.endswith("/text-to-speech"):
            return httpx.Response(200, json={"request_id": "req-1", "status_url": status,
                                             "response_url": result,
                                             "cancel_url": f"{result}/cancel"})
        ok = outcome["job"] == "ok"
        if url == status:
            return httpx.Response(200, json={"status": "COMPLETED", "success": ok,
                                             "error": None if ok else flagged})
        if url == result and ok:
            return httpx.Response(200, json={"audio": {"url": audio, "content_type": "audio/wav",
                                                       "file_name": "req-1.wav", "file_size": 96044},
                                             "units": 0.0021})
        if url == result:
            return httpx.Response(400, json={"error": {
                "code": "PREDICTION_FAILED", "details": flagged,
                "message": "Prediction failed: The text was flagged as unsafe."}})
        if url == audio and outcome["file"] == 200:
            return httpx.Response(200, content=two_second_wav(),
                                  headers={"content-type": "audio/wav"})
        return httpx.Response(404, json={"error": {"type": "not_found", "code": "not_found",
                                                   "message": "No such file."}})

    return answer, audio


def test_real_sunra_speech_reports_its_units_as_cost_and_never_sends_the_key_to_files(
    config, monkeypatch
):
    settings = Settings(practice_mode=False, voice_provider="sunra", **GOOGLE_IDS)

    def make(job: str, file: int):
        answer, audio = sunra_speech_job({"job": job, "file": file})
        sent = fake_network(monkeypatch, answer)
        return sent, audio, voice.speak(LINE, "Puck", settings=settings, config=config)

    sent, audio, call = make("ok", 200)
    said = run(call)
    assert (said.data, said.unit_kind) == (two_second_wav(), UnitKind.audio_seconds)
    assert said.units == approx(2.0) and said.cost_usd == approx(0.0021)
    [submit] = [r for r in sent if r.method == "POST"]
    assert str(submit.url) == f"{SUNRA}/v1/queue/google/gemini-3.8-flash-tts/text-to-speech"
    assert (json.loads(submit.content)["text"], json.loads(submit.content)["voice"]) == (LINE, "Puck")
    for r in sent:
        expected = None if str(r.url) == audio else f"Key {KEYS['sunra_api_key']}"
        assert r.headers.get("authorization") == expected, r.url

    _, _, call = make("failed", 200)
    with pytest.raises(RuntimeError, match="flagged as unsafe") as failed:
        run(call)
    assert not isinstance(failed.value, media.PaidButNotDelivered)

    _, _, call = make("ok", 404)
    with pytest.raises(media.PaidButNotDelivered) as lost:
        run(call)
    assert lost.value.cost_usd == approx(0.0021)


def test_a_returned_link_off_the_providers_own_api_is_refused_before_it_is_requested(
    config, monkeypatch
):
    """Polls, results and OpenRouter downloads carry the key, so the link must keep the
    API's scheme, host and port (P1 fix round, review finding 1)."""
    clip = Settings(practice_mode=False, video_provider="openrouter", **GOOGLE_IDS)
    speech = Settings(practice_mode=False, voice_provider="sunra", **GOOGLE_IDS)
    for settings, link in (
        (clip, "https://collector.example.test/api/v1/videos/job-1"),
        (clip, "http://openrouter.ai/api/v1/videos/job-1"),
        (clip, "https://openrouter.ai:8443/api/v1/videos/job-1"),
        (speech, "https://collector.example.test/v1/queue/requests/req-1/status"),
    ):
        def answer(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                return httpx.Response(200, json={
                    "id": "job-1", "status": "pending", "polling_url": link,
                    "request_id": "req-1", "status_url": link, "response_url": link})
            raise AssertionError(f"The key went to {request.url}")

        sent = fake_network(monkeypatch, answer)
        call = (media.generate_clip("CLIP", 3, resolution="720p", settings=settings, config=config)
                if settings is clip else voice.speak(LINE, "Puck", settings=settings, config=config))
        with pytest.raises(RuntimeError, match="not followed") as refused:
            run(call)
        assert not isinstance(refused.value, media.PaidButNotDelivered), link
        assert [r.method for r in sent] == ["POST"], link


def test_a_finished_or_abandoned_job_counts_as_paid_even_when_nothing_arrives(
    config, monkeypatch
):
    """From a confirmed finish on, and for a job still running when the wait ends, any
    failure is PaidButNotDelivered; no reported cost means the table prices it."""
    status, result = f"{SUNRA}/v1/queue/requests/req-1/status", f"{SUNRA}/v1/queue/requests/req-1"

    def sunra(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"request_id": "req-1", "status_url": status,
                                             "response_url": result})
        if str(request.url) == status:
            return httpx.Response(200, json={"status": "COMPLETED", "success": True, "error": None})
        return httpx.Response(503, json={"error": {"message": "Upstream hiccup."}})

    fake_network(monkeypatch, sunra)
    with pytest.raises(media.PaidButNotDelivered) as lost:
        run(voice.speak(LINE, "Puck", config=config,
                        settings=Settings(practice_mode=False, voice_provider="sunra", **GOOGLE_IDS)))
    assert lost.value.cost_usd is None

    def still_running(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"id": "job-1", "status": "pending",
                                             "polling_url": f"{OPENROUTER}/videos/job-1"})
        return httpx.Response(200, json={"id": "job-1", "status": "in_progress"})

    polls = fake_network(monkeypatch, still_running)
    with pytest.raises(media.PaidButNotDelivered, match="stopped waiting") as lost:
        run(media.generate_clip("CLIP", 3, resolution="720p", config=config, settings=Settings(
            practice_mode=False, video_provider="openrouter", **GOOGLE_IDS)))
    assert lost.value.cost_usd is None and len(polls) > 2


ERROR_SHAPES = {
    "openrouter": lambda status: {"error": {"code": status, "message": "Refused."}},
    "sunra": lambda status: {"error": {"type": "error", "code": str(status), "message": "Refused."}},
    "openai": lambda status: {"error": {"message": "Refused.", "type": "error", "code": None}},
}


@pytest.mark.parametrize("provider, status, words", [
    ("openrouter", 401, "Settings, under API keys"),
    ("openrouter", 402, "credit"),
    ("sunra", 412, "credit"),
    ("sunra", 429, "busy"),
    ("openai", 403, "Settings, under API keys"),
])
def test_a_provider_refusal_becomes_one_plain_sentence(config, monkeypatch, provider, status, words):
    fake_network(monkeypatch, lambda request: httpx.Response(status, json=ERROR_SHAPES[provider](status)))
    ids = OPENAI_IDS if provider == "openai" else GOOGLE_IDS
    settings = Settings(practice_mode=False, image_provider=provider, **ids)

    with pytest.raises(RuntimeError) as refused:
        run(media.generate_image("PIC", settings=settings, config=config))

    message = str(refused.value)
    assert words.lower() in message.lower(), message
    assert "\n" not in message.strip() and len(message) < 300, message
    assert ".env" not in message and "restart" not in message.lower(), message  # K1
    assert not isinstance(refused.value, media.PaidButNotDelivered)


# Who speaks, M7: OpenRouter models that take only a start frame (docs/09-who-speaks.md).
CATALOG = {"data": [
    {"id": "runway/gen-4.5", "supported_frame_images": ["first_frame"], "generate_audio": False},
    {"id": "google/veo-3.1-fast", "supported_frame_images": ["first_frame", "last_frame"],
     "generate_audio": True},
    {"id": "acme/frames-unknown", "supported_frame_images": None, "generate_audio": True},
]}


def openrouter_clips(catalog):
    """Practice off: OpenRouter's public catalog answers `catalog(request)`; each clip job is done at once."""
    job = f"{OPENROUTER}/videos/job-1"

    def answer(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if (request.method, url) == ("GET", f"{OPENROUTER}/videos/models"):
            return catalog(request)
        if (request.method, url) == ("POST", f"{OPENROUTER}/videos"):
            return httpx.Response(202, json={
                "id": "job-1", "polling_url": job, "status": "completed",
                "unsigned_urls": [f"{job}/content?index=0"], "usage": {"cost": 0.28}})
        if url == f"{job}/content?index=0":
            return httpx.Response(200, content=b"REAL-MP4", headers={"content-type": "video/mp4"})
        return httpx.Response(404, json={"error": {"message": f"Nothing here: {url}"}})

    return answer


def frames_sent(config, sent: list[httpx.Request], model: str, frames) -> list[tuple[str, str]]:
    """Makes one real-mode OpenRouter clip; (frame_type, url) of each frame its submit carried."""
    settings = Settings(practice_mode=False, video_provider="openrouter", video_model=model)
    made = run(media.generate_clip("CLIP", 4, resolution="720p", settings=settings, config=config,
                                   frames=frames))
    assert made.data == b"REAL-MP4"
    submit = [r for r in sent if r.method == "POST"][-1]
    return [(f["frame_type"], f["image_url"]["url"])
            for f in json.loads(submit.content).get("frame_images") or []]


def catalog_asks(sent: list[httpx.Request]) -> int:
    return sum(1 for r in sent if str(r.url) == f"{OPENROUTER}/videos/models")


def test_a_start_only_openrouter_model_gets_the_first_frame_only(config, monkeypatch):
    from app.providers import openrouter

    monkeypatch.setattr(openrouter, "_catalog", None)  # not fetched yet in this process
    sent = fake_network(monkeypatch, openrouter_clips(lambda request: httpx.Response(200, json=CATALOG)))
    start, end = png(10), png(20)
    first, last = ("first_frame", data_url(start)), ("last_frame", data_url(end))

    assert frames_sent(config, sent, "runway/gen-4.5", (start,)) == [first]
    assert catalog_asks(sent) == 0  # only a clip with two frames needs to know
    assert frames_sent(config, sent, "runway/gen-4.5", (start, end)) == [first]
    assert frames_sent(config, sent, "google/veo-3.1-fast", (start, end)) == [first, last]
    assert frames_sent(config, sent, "acme/frames-unknown", (start, end)) == [first, last]  # null
    assert frames_sent(config, sent, "acme/not-listed", (start, end)) == [first, last]  # unknown
    assert catalog_asks(sent) == 1  # asked once, then kept for the process


@pytest.mark.parametrize(
    "failure", ["error status", "not json", "unexpected json", "empty data", "no connection"])
def test_a_failed_openrouter_catalog_lookup_sends_both_frames_and_asks_again(
    config, monkeypatch, failure
):
    from app.providers import openrouter

    monkeypatch.setattr(openrouter, "_catalog", None)

    def catalog(request: httpx.Request) -> httpx.Response:
        if failure == "no connection":
            raise httpx.ConnectError("Connection refused", request=request)
        return {
            "error status": httpx.Response(503, json={"error": {"message": "Busy."}}),
            "not json": httpx.Response(200, text="<html>Down for maintenance</html>"),
            "unexpected json": httpx.Response(200, json={"data": "soon"}),
            "empty data": httpx.Response(200, json={"data": {}}),  # kept, it would skip every lookup
        }[failure]

    sent = fake_network(monkeypatch, openrouter_clips(catalog))
    start, end = png(10), png(20)
    both = [("first_frame", data_url(start)), ("last_frame", data_url(end))]

    assert frames_sent(config, sent, "runway/gen-4.5", (start, end)) == both  # as today
    assert frames_sent(config, sent, "runway/gen-4.5", (start, end)) == both
    assert catalog_asks(sent) == 2  # a failure is not kept: the next clip asks again


def test_practice_openrouter_knows_start_only_models_and_never_keeps_its_catalog(
    config, monkeypatch
):
    from app.providers import dry_run, openrouter

    monkeypatch.setattr(openrouter, "_catalog", None)
    sent = record_dry_runs(monkeypatch)
    start, end = png(10), png(20)
    settings = Settings(practice_mode=True, video_provider="openrouter", video_model="runway/gen-4.5")

    clip = run(media.generate_clip("CLIP-S", 4, resolution="720p", settings=settings,
                                   config=config, frames=(start, end)))

    assert is_mp4(clip.data)
    [lookup] = [s for s in sent if (s.method, s.url) == ("GET", f"{OPENROUTER}/videos/models")]
    listed = {m["id"]: (m["supported_frame_images"], m["generate_audio"])
              for m in lookup.answer_json["data"]}
    assert listed["runway/gen-4.5"] == (["first_frame"], False)
    both = (["first_frame", "last_frame"], True)
    assert listed["google/gemini-omni-1.2-flash"] == listed["google/veo-3.1-fast"] == both
    [submit] = posts(sent, f"{OPENROUTER}/videos")
    assert submit.json["frame_images"] == [{**ref(start), "frame_type": "first_frame"}]
    assert openrouter._catalog is None  # practice can never poison a real run

    # A warm real catalog that disagrees is neither used nor changed: practice asks the fake.
    warm = {"runway/gen-4.5": ["first_frame", "last_frame"]}
    monkeypatch.setattr(openrouter, "_catalog", warm)
    run(media.generate_clip("CLIP-T", 4, resolution="720p", settings=settings, config=config,
                            frames=(start, end)))
    assert sum(1 for s in sent if (s.method, s.url) == ("GET", f"{OPENROUTER}/videos/models")) == 2
    assert posts(sent, f"{OPENROUTER}/videos")[-1].json["frame_images"] == [
        {**ref(start), "frame_type": "first_frame"}]
    assert openrouter._catalog is warm and warm == {"runway/gen-4.5": ["first_frame", "last_frame"]}
    assert_only_the_fake(sent, "openrouter", "Bearer dry-run")

    async def with_an_end_frame() -> httpx.Response:
        async with httpx.AsyncClient(transport=dry_run.transport("openrouter"),
                                     headers={"Authorization": f"Bearer {dry_run.KEY}"}) as http:
            return await http.post(f"{OPENROUTER}/videos", json={**submit.json, "frame_images": [
                {**ref(start), "frame_type": "first_frame"}, {**ref(end), "frame_type": "last_frame"}]})

    refused = run(with_an_end_frame())  # the fake refuses what OpenRouter would
    assert 400 <= refused.status_code < 500, refused.text
