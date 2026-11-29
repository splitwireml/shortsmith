"""P1: providers in the app — settings, status, characters, and whole videos (docs/08-providers.md).

No network, no money: practice mode through the app's dry-run fake, or a stand-in provider
behind httpx (see test_providers.py for both, and for the interface choices they rely on).
Further choices where the contract is silent:
- Provider checks on /status come right after `gemini`; a found key reads
  "<Provider> key found (not checked)".
- Settings changes in these tests are written to the Settings row directly; the API's own
  validation is covered by the settings test.
"""

import asyncio
import base64
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest import approx
from sqlalchemy import text
from sqlmodel import Session, SQLModel, col, create_engine, select

from app import costs, pipeline, stitch
from app.db import get_settings, init_db
from app.main import create_app
from app.models import Clip, Lesson, Settings, Video
from app.storage import Storage
from conftest import make_config
from fakes import PLAN, fake_text_agents
from test_assets import (
    CHARACTER, PROMPT_BEFORE_ASSETS, SETTING, add_asset, new_asset, paid_media, pic, two_second_wav)
from test_engine import advance_until_rest, events_for, make_pipeline, queue_video
from test_keyframes import smooth_plan
from test_providers import (
    GOOGLE_IDS, KEYS, OPENAI, OPENAI_BASE, OPENAI_IDS, OPENROUTER, SUNRA, data_url, fake_network,
    png,
    posts, record_dry_runs, sunra_uploads)
from test_voiceover import NO_TALK, loudest_db, stream_seconds

BLOCKED = ("Characters and settings only work with Google for now. Switch clips, pictures and "
           "voices back to Google in Advanced settings to make them.")
MODELS = {  # the defaults the settings page fills in per provider
    "openrouter": GOOGLE_IDS, "sunra": GOOGLE_IDS, "openai": OPENAI_IDS,
    "google": {"video_model": "gemini-omni-1.2-flash", "image_model": "gemini-nano-banana-2.1",
               "voice_model": "gemini-3.8-flash-tts"},
}


@pytest.fixture
def config(tmp_path):
    return make_config(tmp_path, openai_base_url=OPENAI_BASE, **KEYS)


def use(session, *, practice: bool = True, **providers: str) -> None:
    """Switch providers (video=, image=, voice=) with their default models; extra fields pass through."""
    settings = get_settings(session)
    settings.practice_mode = practice
    for kind in ("video", "image", "voice"):
        if kind in providers:
            name = providers.pop(kind)
            setattr(settings, f"{kind}_provider", name)
            setattr(settings, f"{kind}_model", MODELS[name][f"{kind}_model"])
    for field, value in providers.items():
        setattr(settings, field, value)
    session.add(settings)
    session.commit()


def test_providers_are_chosen_per_kind_in_settings_and_old_databases_gain_them(client, tmp_path):
    current = client.get("/api/settings").json()
    assert {k: current[k] for k in ("video_provider", "image_provider", "voice_provider",
                                    "narrator_voice")} == {
        "video_provider": "google", "image_provider": "google", "voice_provider": "google",
        "narrator_voice": "Kore"}

    edits = {"video_provider": "sunra", "video_model": "google/gemini-omni-1.2-flash",
             "image_provider": "openai", "image_model": "gpt-image-2.6-sunburst",
             "voice_provider": "openrouter", "voice_model": "google/gemini-3.8-flash-tts",
             "narrator_voice": "Puck"}
    saved = client.put("/api/settings", json=edits)
    assert saved.status_code == 200, saved.text
    assert {k: saved.json()[k] for k in edits} == edits
    openai_voice = {"voice_provider": "openai", "voice_model": "gpt-4o-mini-tts",
                    "narrator_voice": "alloy", "image_provider": "openrouter",
                    "image_model": "google/gemini-nano-banana-2.1", "video_provider": "openrouter"}
    assert client.put("/api/settings", json=openai_voice).status_code == 200

    for refused in ({"video_provider": "openai"},  # OpenAI makes no video
                    {"image_provider": "midjourney"}, {"voice_provider": "elevenlabs"},
                    {"narrator_voice": ""}):
        assert client.put("/api/settings", json=refused).status_code == 422, refused
    after = client.get("/api/settings").json()
    assert {k: after[k] for k in openai_voice} == openai_voice

    # The new default ids are priced, the Gemini ones exactly as their Google twins.
    for twin in ("gemini-omni-1.2-flash", "gemini-nano-banana-2.1", "gemini-3.8-flash-tts"):
        assert costs.PRICES[f"google/{twin}"] == costs.PRICES[twin]
    assert costs.PRICES["gpt-image-2.6-sunburst"]["per_image"] > 0
    assert {"input_per_1m", "audio_output_per_1m"} <= set(costs.PRICES["gpt-4o-mini-tts"])

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        get_settings(session)
    # The settings table as it was before providers, before the wording steps' providers
    # (docs/14-agents-on-openrouter.md) and before the price store (docs/15-model-picker.md).
    added = {"video_provider": "google", "image_provider": "google", "voice_provider": "google",
             "narrator_voice": "Kore", "planner_provider": "google", "reviewer_provider": "google",
             "analyst_provider": "google", "helper_provider": "google", "model_prices": "{}"}
    with engine.begin() as conn:
        have = {row[1] for row in conn.execute(text("PRAGMA table_info(settings)"))}
        for column in set(added) & have:
            conn.execute(text(f"ALTER TABLE settings DROP COLUMN {column}"))
    init_db(engine)
    with engine.connect() as conn:
        row = conn.execute(text(f"SELECT {', '.join(added)} FROM settings")).one()
    assert tuple(row) == tuple(added.values())


def test_status_checks_each_provider_key_in_use_without_calling_it(tmp_path, monkeypatch):
    monkeypatch.setattr("app.media.check_key", lambda config: True)  # no network in tests
    config = make_config(tmp_path, sunra_api_key=KEYS["sunra_api_key"])  # no OpenAI key
    with TestClient(create_app(config)) as client:
        def checks() -> list[dict]:
            return client.get("/api/status").json()["checks"]

        assert [c["name"] for c in checks()] == ["gemini", "youtube", "ffmpeg", "disk"]
        client.put("/api/settings", json={
            "video_provider": "sunra", "video_model": "google/gemini-omni-1.2-flash",
            "image_provider": "sunra", "image_model": "google/gemini-nano-banana-2.1",
            "voice_provider": "openai", "voice_model": "gpt-4o-mini-tts"})
        found = checks()
        names = [c["name"] for c in found]
        assert names[0] == "gemini" and sorted(names[1:3]) == ["openai", "sunra"], names
        by_name = {c["name"]: c for c in found}
        assert by_name["sunra"] == {"name": "sunra", "ok": True,
                                    "message": "Sunra key found (not checked)"}
        missing = by_name["openai"]
        assert missing["ok"] is True  # practice mode needs no key
        assert missing["message"] == (  # K1 decision 2: Settings, not .env; no restart
            "No OpenAI key was found. Add it in Settings, under API keys, before you turn "
            "practice mode off; practice mode needs no key."), missing

        client.put("/api/settings", json={"practice_mode": False})
        by_name = {c["name"]: c for c in checks()}
        assert (by_name["openai"]["ok"], by_name["sunra"]["ok"]) == (False, True)
        assert "Settings, under API keys" in by_name["openai"]["message"], by_name["openai"]
        assert all(KEYS["sunra_api_key"] not in c["message"] for c in by_name.values())


def test_characters_and_settings_are_google_only_but_are_never_lost(client, session, config):
    from app.assets import characters_allowed

    assert characters_allowed(Settings())
    for blocked in ({"video_provider": "sunra"}, {"image_provider": "openai"},
                    {"voice_provider": "openrouter"}):
        assert not characters_allowed(Settings(**blocked)), blocked

    recipe = make_pipeline(session, extra_notes="Keep it upbeat.", keyframes=False)
    session.add(Lesson(pipeline_id=recipe.id, text="Open on the punchline.", source="you"))
    session.add(Video(pipeline_id=recipe.id, status="published", title="The Moon is drifting away"))
    session.commit()
    mira = new_asset(client, recipe.id, CHARACTER)
    library = new_asset(client, recipe.id, SETTING)
    made = client.post(f"/api/assets/{mira}/make/appearance")  # Google, practice: as today
    assert made.status_code == 200, made.text
    key = made.json()["appearance_key"]

    client.put("/api/settings", json={"image_provider": "openrouter",
                                      "image_model": "google/gemini-nano-banana-2.1"})
    assert client.post("/api/assets/999/make/appearance").status_code == 404
    for asset, aspect in ((mira, "style"), (mira, "voice"), (library, "style")):
        refused = client.post(f"/api/assets/{asset}/make/{aspect}")
        assert (refused.status_code, refused.json()["detail"]) == (409, BLOCKED), aspect
    # Create, edit and delete still work; nothing already made is deleted.
    park = new_asset(client, recipe.id, {**SETTING, "name": "Park"})
    assert client.put(f"/api/assets/{park}", json={**SETTING, "name": "Big park"}).status_code == 200
    assert client.delete(f"/api/assets/{park}").status_code == 204
    assert Storage(config.media_dir).exists(key)

    # The planner is offered no cast: its prompt is exactly the no-assets prompt.
    video = queue_video(session, recipe)
    session.expire_all()
    with fake_text_agents() as calls:
        asyncio.run(pipeline.advance(session, video, config))
    assert calls["planner"][0].prompt == PROMPT_BEFORE_ASSETS

    client.put("/api/settings", json={"image_provider": "google",
                                      "image_model": "gemini-nano-banana-2.1"})
    assert client.post(f"/api/assets/{mira}/make/style").status_code == 200


def test_a_practice_video_through_sunra_openrouter_and_openai_end_to_end(session, config, monkeypatch):
    recipe = make_pipeline(session)  # practice mode, smooth scenes on
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox",
                     pictures=("appearance-practice",), voice_id="practice-voice-1")
    answer = smooth_plan([mira.id], [mira.id], [mira.id])
    answer["scenes"][0]["speaker_id"] = mira.id
    video = queue_video(session, recipe)

    with fake_text_agents(plan=answer):
        asyncio.run(pipeline.advance(session, video, config))  # planned with Google: Mira is cast
        session.refresh(video)
        assert video.plan["scenes"][0]["speaker_id"] == mira.id
        use(session, video="sunra", image="openrouter", voice="openai", narrator_voice="alloy")
        sent = record_dry_runs(monkeypatch)
        advance_until_rest(session, video, config)

    assert video.status == "awaiting_approval", video.error
    storage = Storage(config.media_dir)
    scenes = video.plan["scenes"]
    # Mira was planned before the switch, but nothing of her is sent anywhere.
    face = pic("Mira", "appearance-practice")
    assert all(face not in s.body and base64.b64encode(face) not in s.body for s in sent)
    assert {s.provider for s in sent} == {"sunra", "openrouter", "openai"}

    # OpenRouter draws the thumbnail, then five frames from the thumbnail alone.
    thumb = storage.path(f"videos/{video.id}/thumb.png").read_bytes()
    pictures = [s.json for s in posts(sent, f"{OPENROUTER}/images")]
    assert len(pictures) == 6
    assert pictures[0]["prompt"] == PLAN["thumbnail_prompt"]
    assert not pictures[0].get("input_references")
    for body in pictures[1:]:
        assert [r["image_url"]["url"] for r in body["input_references"]] == [data_url(thumb)]
        assert "In this picture" not in body["prompt"]

    # The narrator speaks each line on OpenAI, then Sunra animates the clip between its frames.
    speeches = posts(sent, f"{OPENAI}/audio/speech")  # OpenAI itself, never OPENAI_BASE_URL (M1)
    assert [(s.json["input"], s.json["voice"], s.json["model"]) for s in speeches] == [
        (scene["narration"], "alloy", "gpt-4o-mini-tts") for scene in PLAN["scenes"]]
    submits = posts(sent, f"{SUNRA}/v1/queue/google/gemini-omni-1.2-flash/image-to-video")
    order = ["speech" if s in speeches else "clip" for s in sent if s in speeches or s in submits]
    assert order == ["speech", "clip"] * 3
    uploads = sunra_uploads(sent)
    clips = session.exec(select(Clip).where(Clip.video_id == video.id).order_by(col(Clip.index))).all()
    for clip, submit in zip(clips, submits, strict=True):
        start, end = pipeline.clip_frame_keys(storage, clip, scenes)
        body = submit.json
        assert uploads[body["image"]] == storage.path(start).read_bytes()
        assert uploads[body["last_image"]] == storage.path(end).read_bytes()
        assert (body["duration"], body["aspect_ratio"]) == (3, "9:16")
        assert body["prompt"].rstrip().endswith(NO_TALK), body["prompt"]
        assert "Narration" not in body["prompt"] and "In this scene" not in body["prompt"]
        stored = storage.path(clip.storage_key)
        assert loudest_db(stored) > -40  # the narrator's line was mixed in
        assert stream_seconds(stored, "a") == approx(3, abs=0.1)
    assert storage.exists(f"videos/{video.id}/final.mp4")

    events = sorted(events_for(session, video), key=lambda e: e.id)
    assert {e.stage for e in events} == {"planning", "thumbnail", "frames", "voice", "video",
                                         "review"}
    assert all(e.cost_usd == 0 for e in events if e.stage not in ("planning", "review"))
    spoken = [e for e in events if e.stage == "voice"]
    assert [(e.model, e.unit_kind, e.reason) for e in spoken] == [
        ("gpt-4o-mini-tts", "audio_seconds", f"Clip {n} of 3 — voice-over by the narrator")
        for n in (1, 2, 3)]
    assert [e.units for e in spoken] == approx([1.6, 2.0, 2.0], abs=0.1)  # words ÷ 2.5
    assert [e.stage for e in events if e.stage in ("voice", "video")] == ["voice", "video"] * 3
    assert {e.model for e in events if e.stage in ("thumbnail", "frames")} == {
        "google/gemini-nano-banana-2.1"}


def provider_bills():
    """OpenRouter pictures and clips, Sunra speech, each answer carrying its own cost.

    The first video job finishes, but its file can never be downloaded.
    """
    jobs: list[str] = []
    speeches: list[str] = []

    def answer(request):
        url, method = str(request.url), request.method
        if (method, url) == ("POST", f"{OPENROUTER}/images"):
            return httpx.Response(200, json={"created": 1, "data": [
                {"b64_json": data_url(png(1)).split(",")[1], "media_type": "image/png"}],
                "usage": {"cost": 0.05}})
        if (method, url) == ("POST", f"{OPENROUTER}/videos"):
            job = f"{OPENROUTER}/videos/job-{len(jobs)}"
            jobs.append(job)
            return httpx.Response(202, json={"id": job, "polling_url": job, "status": "pending"})
        if url in jobs:
            return httpx.Response(200, json={"status": "completed", "usage": {"cost": 0.42},
                                             "unsigned_urls": [f"{url}/content?index=0"]})
        if url == f"{OPENROUTER}/videos/job-0/content?index=0":
            return httpx.Response(500, json={"error": {"code": 500, "message": "Hiccup."}})
        if url.endswith("/content?index=0"):
            return httpx.Response(200, content=b"REAL-MP4")
        if method == "POST" and url.endswith("/text-to-speech"):
            n = len(speeches)
            speeches.append(f"s{n}")
            return httpx.Response(200, json={
                "request_id": f"s{n}", "status_url": f"{SUNRA}/v1/queue/requests/s{n}/status",
                "response_url": f"{SUNRA}/v1/queue/requests/s{n}"})
        if url.startswith(f"{SUNRA}/v1/queue/requests/") and url.endswith("/status"):
            return httpx.Response(200, json={"status": "COMPLETED", "success": True, "error": None})
        if url.startswith(f"{SUNRA}/v1/queue/requests/"):
            return httpx.Response(200, json={"audio": {"url": "https://assets.sunra.test/a.wav"},
                                             "units": 0.0021})
        if url == "https://assets.sunra.test/a.wav":
            return httpx.Response(200, content=two_second_wav())
        return httpx.Response(404, json={"error": {"code": 404, "message": f"No {method} {url}"}})

    return answer


def test_real_runs_record_the_providers_own_costs_even_for_a_lost_clip(session, config, monkeypatch):
    recipe = make_pipeline(session)
    video = queue_video(session, recipe)
    with fake_text_agents():
        asyncio.run(pipeline.advance(session, video, config))  # planned in practice
    use(session, practice=False, video="openrouter", image="openrouter", voice="sunra",
        narrator_voice="Puck")
    sent = fake_network(monkeypatch, provider_bills())
    mixed: list[bytes] = []

    def mix(clip_path, wav_path, out_path):
        mixed.append(Path(wav_path).read_bytes())
        Path(out_path).write_bytes(b"MIXED " + Path(clip_path).read_bytes())

    monkeypatch.setattr(stitch, "mix_voice", mix)
    monkeypatch.setattr(stitch, "stitch", lambda paths, out, resolution: out.write_bytes(b"final"))

    asyncio.run(pipeline.advance(session, video, config))  # clip 1's file is lost
    session.refresh(video)
    assert (video.status, video.failed_status) == ("failed", "generating")
    video.status = "generating"  # what Retry does
    session.add(video)
    session.commit()
    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    paid = [e for e in sorted(events_for(session, video), key=lambda e: e.id)
            if e.stage != "planning"]
    assert [(e.stage, e.cost_usd) for e in paid] == [
        ("thumbnail", approx(0.05)),
        ("voice", approx(0.0021)), ("video", approx(0.42)),  # paid for, file lost
        *[("voice", approx(0.0021)), ("video", approx(0.42))] * 3]
    lost = paid[2]
    assert "never arrived" in lost.reason
    assert (lost.units, lost.unit_kind) == (3, "video_seconds")
    assert all(e.reason.endswith("voice-over by the narrator") for e in paid if e.stage == "voice")
    assert mixed == [two_second_wav()] * 3
    voices = [r for r in sent if str(r.url).endswith("/text-to-speech")]
    assert {r.content.count(b'"Puck"') for r in voices} == {1}
    assert all(r.headers["authorization"] == f"Bearer {KEYS['openrouter_api_key']}"
               for r in sent if str(r.url).startswith(OPENROUTER))


def test_the_narrators_lines_are_reserved_in_the_budget(session, config, monkeypatch):
    recipe = make_pipeline(session)
    video = queue_video(session, recipe)
    with fake_text_agents():
        asyncio.run(pipeline.advance(session, video, config))  # planned in practice
    use(session, practice=False, voice="openai")
    settings = get_settings(session)
    spent = sum(e.cost_usd for e in events_for(session, video))
    media_usd = costs.estimate_video_usd(settings, 9, "1080p") + costs.estimate_image_usd(settings)
    settings.per_video_cap_usd = spent + media_usd + 0.05  # room for two lines at $0.02, not three
    session.add(settings)
    session.commit()
    seen = paid_media(monkeypatch)

    asyncio.run(pipeline.advance(session, video, config))
    session.refresh(video)
    assert (video.status, video.failed_status) == ("failed", "generating")
    assert "limit for one video" in video.error
    assert (seen.images, seen.clips) == ([], [])

    use(session, practice=False, voice="google")  # the clip speaks: nothing to reserve
    video.status = "generating"
    session.add(video)
    session.commit()
    asyncio.run(pipeline.advance(session, video, config))
    session.refresh(video)
    assert video.status == "reviewing", video.error
    assert len(seen.clips) == 3
