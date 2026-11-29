"""U1: the restart and update routes, the hourly step, and Settings.auto_update
(docs/11-restart-and-update.md, "Tests" and "Manager decisions").

No git here: `updates.check` is patched, or runs on make_config's `repo_dir`, a temp folder
with no .git. No `app.state.server` exists in tests, so nothing really stops; a route asks
for a restart by setting `app.state.exit_code` (3 restart, 4 update).
"""

from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, text

from app.db import get_settings, init_db
from app.main import create_app
from app.models import Video
from conftest import call, make_config
from test_costs import make_pipeline

BUSY = "being made or uploaded"
EMPTY = {"can_update": None, "version": None, "version_date": None, "behind": 0, "changes": [],
         "problem": None, "checked_at": None}


def local(tmp_path, **fields) -> TestClient:
    return TestClient(create_app(make_config(tmp_path, **fields)), base_url="http://127.0.0.1")


def found(**fields) -> dict:
    """A `check` result: up to date unless a test says otherwise."""
    return {"can_update": True, "version": "9d376f0", "version_date": "2026-11-29T10:00:00+01:00",
            "behind": 0, "changes": [], "problem": None,
            "checked_at": "2026-11-29T10:42:00+00:00", **fields}


def fake_check(monkeypatch, result: dict) -> list[tuple]:
    calls: list[tuple] = []

    def check(repo, failed=""):
        calls.append((repo, failed))
        return result

    monkeypatch.setattr("app.updates.check", check)
    return calls


def add_video(app, status: str) -> None:
    with Session(app.state.engine) as s:
        s.add(Video(pipeline_id=make_pipeline(s).id, status=status, title="A video"))
        s.commit()


def test_tests_check_a_temp_folder_and_the_launcher_passes_a_failed_version(
        tmp_path, monkeypatch):
    config = make_config(tmp_path)
    assert config.repo_dir == tmp_path / "repo"
    assert not (config.repo_dir / ".git").exists()
    assert config.update_failed == ""
    monkeypatch.setenv("UPDATE_FAILED", "abc123")  # the launcher sets it in the server's env
    assert make_config(tmp_path).update_failed == "abc123"


def test_updates_show_the_last_check_and_when_the_app_started(tmp_path, monkeypatch):
    with local(tmp_path) as c:
        before = c.get("/api/updates")
        assert before.status_code == 200, before.text
        before = before.json()
        started = before.pop("started_at")
        assert before == EMPTY  # nothing checked yet
        datetime.fromisoformat(started)

        waiting = found(behind=1, changes=["Nicer captions"])
        fake_check(monkeypatch, waiting)
        checked = c.post("/api/updates/check")
        assert checked.status_code == 200, checked.text
        assert checked.json() == {**waiting, "started_at": started}
        assert c.get("/api/updates").json() == checked.json()


def test_a_copy_without_git_says_so_and_can_still_restart(tmp_path):
    with local(tmp_path) as c:
        checked = c.post("/api/updates/check").json()
        assert checked["can_update"] is False
        assert "downloaded as a ZIP" in checked["problem"]
        r = c.post("/api/updates/apply")
        assert r.status_code == 409 and "downloaded as a ZIP" in r.json()["detail"], r.text
        assert c.app.state.exit_code is None
        assert c.post("/api/restart").json() == {"restarting": True}
        assert c.app.state.exit_code == 3


def test_restart_asks_the_launcher_for_a_fresh_start(tmp_path):
    with local(tmp_path) as c:
        add_video(c.app, "published")  # finished videos don't hold it up
        c.app.state.server = SimpleNamespace(should_exit=False)  # stands in for uvicorn's Server
        r = c.post("/api/restart")
        assert r.status_code == 200, r.text
        assert r.json() == {"restarting": True}
        assert c.app.state.exit_code == 3
        assert c.app.state.server.should_exit is True  # uvicorn shuts down gracefully


def test_update_restarts_only_when_github_has_something_new(tmp_path, monkeypatch):
    with local(tmp_path, update_failed="abc123") as c:
        fake_check(monkeypatch, found())
        r = c.post("/api/updates/apply")
        assert r.status_code == 409 and "already up to date" in r.json()["detail"], r.text

        problem = "This copy has changes that aren't on GitHub yet, so it won't update over them."
        fake_check(monkeypatch, found(behind=2, problem=problem))
        r = c.post("/api/updates/apply")
        assert (r.status_code, r.json()["detail"]) == (409, problem)
        assert c.app.state.exit_code is None

        c.app.state.server = SimpleNamespace(should_exit=False)
        calls = fake_check(monkeypatch, found(behind=2, changes=["B", "A"]))
        r = c.post("/api/updates/apply")
        assert r.status_code == 200, r.text
        assert r.json() == {"restarting": True}
        assert (c.app.state.exit_code, c.app.state.server.should_exit) == (4, True)
        assert calls == [(c.app.state.config.repo_dir, "abc123")]  # a fresh check, every time


@pytest.mark.parametrize("status", ["queued", "generating", "reviewing", "approved", "publishing"])
def test_restart_and_update_wait_while_a_video_is_being_made(tmp_path, monkeypatch, status):
    # Stopping mid-stage loses paid clips; a cut upload becomes a "check your channel" failure.
    fake_check(monkeypatch, found(behind=1))
    with local(tmp_path) as c:
        add_video(c.app, status)  # after start-up, which would fail a `publishing` video
        for url in ("/api/restart", "/api/updates/apply"):
            r = c.post(url)
            assert r.status_code == 409 and BUSY in r.json()["detail"], (url, r.text)
        assert c.app.state.exit_code is None


@pytest.mark.parametrize("method, url, body", [
    ("POST", "/api/restart", None),
    ("POST", "/api/updates/check", None),
    ("POST", "/api/updates/apply", None),
    ("PUT", "/api/settings/keys", {"openai": "rebind-key-12345678"}),
])
def test_only_shortsmith_on_this_computer_can_restart_update_or_change_keys(
        tmp_path, method, url, body):
    # A cross-site POST with no body needs no preflight, so the browser alone does not stop it.
    config = make_config(tmp_path)
    config.env_path.write_text("FOO=bar\n")
    app = create_app(config)
    for base_url, origin in [("http://evil.example", None),  # DNS rebinding
                             ("http://127.0.0.1", "http://evil.example"),
                             ("http://127.0.0.1", "null")]:
        headers = {"Origin": origin} if origin else {}
        with TestClient(app, base_url=base_url) as c:
            r = c.request(method, url, json=body, headers=headers)
        assert r.status_code == 403, (base_url, origin, r.text)
        assert "this computer" in r.json()["detail"]
        assert app.state.exit_code is None
        assert config.env_path.read_text() == "FOO=bar\n"

    with TestClient(app, base_url="http://127.0.0.1") as c:
        r = c.request(method, url, json=body, headers={"Origin": "http://localhost:8484"})
    assert r.status_code != 403, r.text


QUIET = dict(auto=True, behind=1, problem=None, busy=False)


@pytest.mark.parametrize("case, exit_code", [
    ({}, 4),
    ({"auto": False}, None),
    ({"busy": True}, None),
    ({"problem": "Some of Shortsmith's files were changed on this computer, "
                 "so it won't update over them."}, None),
    ({"behind": 0}, None),
])
def test_the_hourly_check_updates_by_itself_only_when_switched_on_and_quiet(
        tmp_path, monkeypatch, case, exit_code):
    from app.api.system import step

    case = {**QUIET, **case}
    result = found(behind=case["behind"], problem=case["problem"])
    calls = fake_check(monkeypatch, result)
    app = create_app(make_config(tmp_path, update_failed="abc123"))
    with Session(app.state.engine) as s:
        settings = get_settings(s)
        settings.auto_update = case["auto"]
        s.add(settings)
        s.commit()
    if case["busy"]:
        add_video(app, "generating")

    call(step, app)
    assert app.state.exit_code == exit_code
    assert app.state.update == result  # the banner and the card show it
    assert calls == [(app.state.config.repo_dir, "abc123")]
    app.state.engine.dispose()


def test_auto_update_is_off_until_switched_on_and_old_databases_gain_it(client, tmp_path):
    assert client.get("/api/settings").json()["auto_update"] is False
    saved = client.put("/api/settings", json={"auto_update": True})
    assert saved.status_code == 200 and saved.json()["auto_update"] is True, saved.text
    assert client.get("/api/settings").json()["auto_update"] is True

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        get_settings(s)
    with engine.begin() as conn:  # the settings table as it was before U1
        have = {row[1] for row in conn.execute(text("PRAGMA table_info(settings)"))}
        if "auto_update" in have:
            conn.execute(text("ALTER TABLE settings DROP COLUMN auto_update"))
    init_db(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT auto_update FROM settings")).scalar_one() == 0  # False
    engine.dispose()
