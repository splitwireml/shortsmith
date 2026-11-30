import json
import re
import shutil
from collections import namedtuple

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.main import create_app
from app.models import Settings
from conftest import FAKE_GEMINI_KEY, make_config

PIPELINE = {
    "name": "Space facts", "niche": "astronomy", "objective": "grow subscribers",
    "audience": "curious teens", "region_notes": "", "genre": "educational",
    "art_style": "bold cartoon", "target_seconds": 30, "every_days": 2, "videos_per_run": 1,
    "approval_mode": "manual", "auto_approve_score": 8, "visibility": "private", "extra_notes": "",
    "clip_seconds": 3, "clip_buffer_pct": 0,  # matches the fake plan's 3 s scenes
}
DEFAULT_SETTINGS = {
    "monthly_budget_usd": 30, "per_video_cap_usd": 6, "retention_days": 14, "max_storage_gb": 5,
    "practice_mode": True, "onboarding_done": False, "auto_update": False,
    "planner_model": "gemini-4-hydrogen", "planner_effort": "high",
    "reviewer_model": "gemini-4-argon", "reviewer_effort": "high",
    "analyst_model": "gemini-4-hydrogen", "analyst_effort": "medium",
    "helper_model": "gemini-4-hydrogen", "helper_effort": "low",
    "video_model": "gemini-omni-1.2-flash",
    "image_model": "gemini-nano-banana-2.1",
}


def test_pipeline_crud(client):
    created = client.post("/api/pipelines", json=PIPELINE)
    assert created.is_success, created.text
    pipeline = created.json()
    pid = pipeline["id"]
    assert {k: pipeline[k] for k in PIPELINE} == PIPELINE
    # A new recipe starts paused: saving one must never start spending.
    assert (pipeline["active"], pipeline["last_run_at"]) == (False, None)
    assert [p["id"] for p in client.get("/api/pipelines").json()] == [pid]
    assert client.get(f"/api/pipelines/{pid}").json()["name"] == "Space facts"

    # The UI sends back what it loaded; read-only fields (id, created_at…) are ignored.
    resumed = client.put(f"/api/pipelines/{pid}", json={**pipeline, "active": True, "every_days": 3})
    assert resumed.status_code == 200, resumed.text
    assert (resumed.json()["active"], resumed.json()["every_days"]) == (True, 3)
    assert client.get(f"/api/pipelines/{pid}").json()["active"] is True

    assert client.delete(f"/api/pipelines/{pid}").is_success
    missing = client.get(f"/api/pipelines/{pid}")
    assert missing.status_code == 404
    assert isinstance(missing.json()["detail"], str)
    assert client.put(f"/api/pipelines/{pid}", json=PIPELINE).status_code == 404
    assert client.get("/api/pipelines").json() == []

    assert client.post("/api/pipelines", json={**PIPELINE, "target_seconds": 5}).status_code == 422  # P1: 15–60 s


def test_make_a_video_now_still_works_on_a_paused_recipe(client):
    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    queued = client.post(f"/api/pipelines/{pid}/run", json={"count": 1})
    assert queued.status_code == 201, queued.text
    assert queued.json()[0]["status"] == "queued"


def test_cost_estimate_for_the_recipe_form(client):
    from pytest import approx

    # 1080p defaults: 30 s of video + one thumbnail, twice every two days.
    estimate = client.get(
        "/api/costs/estimate",
        params={"seconds": 30, "every_days": 2, "videos_per_run": 2},
    )
    assert estimate.status_code == 200, estimate.text
    assert estimate.json()["per_video_usd"] == approx(30 * 8688 * 12 / 1e6 + 0.0336)
    assert estimate.json()["per_month_usd"] == approx(estimate.json()["per_video_usd"] * 30)


def test_presets_fill_every_field_and_save_as_is(client):
    # Doc is silent on shape: a list of pipeline-form dicts whose `name` is the preset name.
    # "Blank" is the empty form, not a preset.
    presets = client.get("/api/presets").json()
    assert {"Educational", "Animals", "Comedy", "Motivation", "Facts"} <= {p["name"] for p in presets}
    for preset in presets:
        assert PIPELINE.keys() <= preset.keys(), preset["name"]
        assert all(preset[k] for k in ("niche", "objective", "audience", "genre", "art_style"))
        assert 15 <= preset["target_seconds"] <= 60
        assert preset["approval_mode"] in ("manual", "auto")
        assert preset["visibility"] in ("private", "unlisted", "public")
        saved = client.post("/api/pipelines", json=preset)
        assert saved.is_success, saved.text
        assert {k: saved.json()[k] for k in PIPELINE} == {k: preset[k] for k in PIPELINE}


def test_settings_defaults_and_round_trip(client, session):
    current = client.get("/api/settings").json()
    assert {k: current[k] for k in DEFAULT_SETTINGS} == DEFAULT_SETTINGS

    edits = {"monthly_budget_usd": 50, "practice_mode": False, "planner_effort": "medium",
             "onboarding_done": True}
    saved = client.put("/api/settings", json={**current, **edits})
    assert saved.status_code == 200, saved.text
    assert {k: saved.json()[k] for k in edits} == edits
    assert client.get("/api/settings").json() == saved.json()
    assert len(session.exec(select(Settings)).all()) == 1  # exactly one row


def test_status_reports_each_check(client, monkeypatch):
    monkeypatch.setattr("app.media.check_key", lambda config: True)  # no network in tests
    status = client.get("/api/status").json()
    checks = {c["name"]: c for c in status["checks"]}
    # Doc is silent on check names; these are the four in H2.
    assert set(checks) == {"gemini", "youtube", "ffmpeg", "disk"}
    for check in checks.values():
        assert isinstance(check["ok"], bool) and check["message"]
    assert checks["gemini"]["ok"] is True  # the (patched) live key check passed
    assert checks["youtube"]["ok"] is False  # no token in the temp data folder
    assert (status["onboarding_done"], status["practice_mode"]) == (False, True)


def test_status_says_when_the_key_could_not_be_checked(client, monkeypatch):
    monkeypatch.setattr("app.media.check_key", lambda config: None)  # Google did not answer
    checks = {c["name"]: c for c in client.get("/api/status").json()["checks"]}
    assert checks["gemini"]["ok"] is False
    assert "could not check" in checks["gemini"]["message"].lower()


def test_status_explains_what_is_broken(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr("app.media.check_key", lambda config: False)  # no network in tests
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    monkeypatch.setattr(shutil, "disk_usage", lambda path: usage(10**12, 10**12 - 10**8, 10**8))
    with TestClient(create_app(make_config(tmp_path, gemini_api_key=""))) as client:
        checks = {c["name"]: c for c in client.get("/api/status").json()["checks"]}
    for name in ("gemini", "ffmpeg", "disk"):  # no key, no ffmpeg, 100 MB free
        assert checks[name]["ok"] is False, name
        assert checks[name]["message"], name


def test_no_secret_in_any_response(config, monkeypatch):
    monkeypatch.setattr("app.media.check_key", lambda config: True)  # /status must not call out
    token_secret = "test-refresh-token-must-never-leak"
    pasted = "test-pasted-key-must-never-leak"  # K1: keys saved in Settings never come back
    # Y1: the Google sign-in details are never echoed either, not even the (public) client ID.
    client_id = "test-client-id-must-never-leak.apps.googleusercontent.com"
    client_secret = "test-client-secret-must-never-leak"
    (config.data_dir / "youtube_token.json").write_text(
        json.dumps({"token": token_secret, "refresh_token": token_secret}))
    # Server errors stay loud: a broken route must fail here, not pass
    # as a harmless empty page. The seeds below give id / key "1" to
    # every GET that takes one: pipeline 1, video 1, media file "1".
    config.media_dir.mkdir(parents=True, exist_ok=True)
    (config.media_dir / "1").write_bytes(b"x")
    # Saving keys is guarded to this computer, so this client is 127.0.0.1 (K1 decision 4).
    with TestClient(create_app(config), base_url="http://127.0.0.1") as c:
        assert c.post("/api/pipelines", json=PIPELINE).is_success
        assert c.post("/api/pipelines/1/run", json={"count": 1}).is_success
        responses = [
            c.put("/api/settings", json=c.get("/api/settings").json()),
            c.put("/api/settings/keys", json={
                **{name: pasted for name in ("gemini", "openrouter", "sunra", "openai")},
                "google_client_id": client_id, "google_client_secret": client_secret}),
        ]
        # Saved for real, so the checks below are not vacuous.
        assert client_secret in config.env_path.read_text()
        # Every GET route, today's and future sprints'. Enumerated via OpenAPI:
        # FastAPI 0.165 keeps included routers un-flattened in app.routes.
        # docs/15: /models needs its provider and kind; Google's list is built in (no network).
        needs = {"/api/models": {"provider": "google", "kind": "text"}}
        for path, ops in c.get("/openapi.json").json()["paths"].items():
            if "get" in ops:
                responses.append(c.get(re.sub(r"\{[^}]+\}", "1", path), params=needs.get(path)))
    assert len(responses) >= 7
    for r in responses:
        assert r.status_code == 200, f"{r.request.method} {r.request.url}: {r.text}"
        assert FAKE_GEMINI_KEY not in r.text, r.request.url
        assert token_secret not in r.text, r.request.url
        assert pasted not in r.text, r.request.url
        assert client_id not in r.text and client_secret not in r.text, r.request.url



def test_old_database_gains_recipe_video_columns_and_planner_counts_clips(tmp_path):
    from sqlalchemy import text
    from sqlmodel import Session, SQLModel, create_engine

    from app.agents.brief import brief_prompt, clip_range
    from app.db import init_db
    from app.models import Pipeline

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:  # the recipe table as it was before these columns
        for column in ("video_resolution", "clip_seconds", "clip_buffer_pct", "keyframes",
                       "voice_style", "narrator_name", "narrator_voice_prompt",
                       "match_look", "look_setting_words", "look_cast_words",
                       "look_setting_key", "look_cast_key"):
            conn.execute(text(f"ALTER TABLE pipeline DROP COLUMN {column}"))
        conn.execute(text(
            "INSERT INTO pipeline (name, niche, objective, audience, region_notes, genre, art_style,"
            " target_seconds, every_days, videos_per_run, approval_mode, auto_approve_score,"
            " visibility, extra_notes, created_at, active) VALUES ('old', 'n', 'o', 'a', '', 'g',"
            " 's', 30, 1, 1, 'manual', 8, 'private', '', '2026-01-01', 1)"
        ))
    init_db(engine)
    with engine.connect() as conn:  # who speaks: an old recipe reads as legacy
        row = conn.execute(text(
            "SELECT voice_style, narrator_name, narrator_voice_prompt FROM pipeline")).one()
    legacy = ("legacy", "Nova", "a warm, clear female voice, friendly and calm, at a steady pace")
    assert tuple(row) == legacy
    with Session(engine) as session:
        old = session.get(Pipeline, 1)
        assert (old.video_resolution, old.clip_seconds, old.clip_buffer_pct) == ("1080p", 15, 10)
        assert old.keyframes is True  # smooth scenes arrive switched on
        assert (old.voice_style, old.narrator_name, old.narrator_voice_prompt) == legacy
        # Look pictures (docs/16): an old recipe reads switched off, so its videos stay legacy.
        assert old.match_look is False
        assert (old.look_setting_words, old.look_cast_words) == ("", "")
        assert (old.look_setting_key, old.look_cast_key) == (None, None)
        assert clip_range(old) == (10, 10)  # so the migrated recipe's clips stop at 10 s
    assert "Who speaks" not in brief_prompt(old, [], [])

    old.keyframes = False  # the counts below describe the old, uncapped ranges
    old.target_seconds = 30
    assert "Use 2 scenes" in brief_prompt(old, [], [])
    assert clip_range(old) == (14, 15)  # 15 s ± 10%, never past the model's 15 s
    old.clip_seconds, old.clip_buffer_pct = 10, 20
    assert "Use 3 scenes" in brief_prompt(old, [], [])
    assert clip_range(old) == (8, 12)
    old.clip_seconds = 3
    assert clip_range(old) == (3, 3)  # never under the model's 3 s
    old.target_seconds, old.clip_seconds = 48, 15  # 15 s ± 20% is 12-15 s: 3 clips stop at 45 s
    assert "Use 4 scenes" in brief_prompt(old, [], [])


# interrupted: an earlier start-up added the column but stopped before marking the videos.
@pytest.mark.parametrize("interrupted", [False, True], ids=["column-added", "column-already-there"])
def test_old_database_gains_video_practice_and_old_practice_videos_are_marked(
    tmp_path, interrupted
):
    from datetime import timedelta

    from sqlalchemy import inspect, text
    from sqlmodel import Session, SQLModel, create_engine

    from app.db import init_db
    from app.models import CostEvent, Pipeline, Video

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        recipe = Pipeline.model_validate(PIPELINE)
        session.add(recipe)
        session.commit()
        videos = [Video(pipeline_id=recipe.id, title=t) for t in ("practice", "real", "planned", "reused")]
        session.add_all(videos)
        session.commit()
        practice, real, planned, reused = (v.id for v in videos)
        session.add_all([  # free clips mean practice media; a free plan alone does not
            CostEvent(video_id=practice, stage="video", model="m", cost_usd=0, reason="Clip"),
            CostEvent(video_id=real, stage="video", model="m", cost_usd=0.21, reason="Clip"),
            CostEvent(video_id=planned, stage="planning", model="m", cost_usd=0, reason="Plan"),
            # A deleted video's free clip; its ledger row kept the id SQLite gave "reused".
            CostEvent(video_id=reused, stage="video", model="m", cost_usd=0, reason="Clip",
                      created_at=videos[3].created_at - timedelta(days=1)),
        ])
        session.commit()
    if not interrupted and "practice" in {c["name"] for c in inspect(engine).get_columns("video")}:
        with engine.begin() as conn:  # the video table as it was before the column
            conn.execute(text("ALTER TABLE video DROP COLUMN practice"))

    init_db(engine)
    init_db(engine)  # every start-up runs it again

    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, practice FROM video ORDER BY id")).all()
    assert rows == [(practice, 1), (real, 0), (planned, 0), (reused, 0)]
