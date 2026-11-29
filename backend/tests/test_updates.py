"""U1: the update check, apply, rollback and the launcher (docs/11-restart-and-update.md).

Real git runs only inside tmp_path, with the owner's git config shut out (decision 14):
a bare `origin.git` stands in for GitHub, `copy` is the Shortsmith folder being updated,
and `other` is a second clone that pushes new versions. uv and pnpm never run for real:
`uv_sync` / `build_frontend` are patched, or are fake scripts in a temp folder.
"""

import importlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import REPO, make_config

KEYS = {"can_update", "version", "version_date", "behind", "changes", "problem", "checked_at"}


@pytest.fixture
def updates():
    # Imported per test, so each one fails on its own until app/updates.py exists.
    return importlib.import_module("app.updates")


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


@pytest.fixture
def repos(tmp_path, monkeypatch):
    for name in [n for n in os.environ if n.startswith("GIT_")]:
        monkeypatch.delenv(name)  # a GIT_DIR from a git hook would point at the real repo
    (tmp_path / "gitconfig").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "Shortsmith Test")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "test@example.invalid")

    seed = tmp_path / "seed"
    for path in ("backend/app.py", "frontend/page.txt"):
        (seed / path).parent.mkdir(parents=True, exist_ok=True)
        (seed / path).write_text("First version\n")
    git(tmp_path, "init", "-q", "-b", "main", "seed")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "First version")
    git(tmp_path, "clone", "-q", "--bare", "seed", "origin.git")
    git(tmp_path, "clone", "-q", "origin.git", "copy")
    git(tmp_path, "clone", "-q", "origin.git", "other")
    return SimpleNamespace(origin=tmp_path / "origin.git", copy=tmp_path / "copy",
                           other=tmp_path / "other")


def publish(repos, *subjects: str, path: str = "backend/app.py") -> str:
    """Push one commit per subject to "GitHub"; returns the new upstream sha."""
    for subject in subjects:
        (repos.other / path).write_text(subject + "\n")
        git(repos.other, "commit", "-qam", subject)
    git(repos.other, "push", "-q")
    return git(repos.other, "rev-parse", "HEAD")


def record_tools(updates, monkeypatch) -> list[tuple[str, Path]]:
    ran: list[tuple[str, Path]] = []
    for name in ("uv_sync", "build_frontend"):
        monkeypatch.setattr(updates, name, lambda repo, name=name: ran.append((name, Path(repo))))
    return ran


def test_tests_can_never_run_git_uv_or_pnpm_in_the_real_repo(tmp_path):
    # Harmless commands, so even a broken guard changes nothing.
    refused = [
        (["git", "--version"], REPO),
        (["git", "-C", str(REPO), "--version"], tmp_path),
        (["uv", "--version"], None),  # no cwd: pytest runs in backend/
        (["pnpm.cmd", "--version"], REPO / "frontend"),
        ("git --version", REPO),  # through a shell
    ]
    for args, cwd in refused:
        with pytest.raises(PermissionError, match="real repo"):
            subprocess.run(args, cwd=cwd, shell=isinstance(args, str), capture_output=True)
    assert subprocess.run(["git", "--version"], cwd=tmp_path, capture_output=True).returncode == 0


def test_check_lists_what_is_waiting_on_github_without_changing_the_copy(updates, repos):
    before = git(repos.copy, "rev-parse", "HEAD")
    assert updates.check(repos.copy)["behind"] == 0

    publish(repos, "Nicer captions")
    found = updates.check(repos.copy)
    assert set(found) == KEYS
    assert (found["can_update"], found["behind"], found["changes"], found["problem"]) == (
        True, 1, ["Nicer captions"], None)
    assert found["version"] == git(repos.copy, "rev-parse", "--short", "HEAD")
    datetime.fromisoformat(found["version_date"])
    datetime.fromisoformat(found["checked_at"])

    publish(repos, *(f"Change {n}" for n in range(2, 7)))
    found = updates.check(repos.copy)
    assert found["behind"] == 6
    assert found["changes"] == ["Change 6", "Change 5", "Change 4", "Change 3", "Change 2"]
    assert git(repos.copy, "rev-parse", "HEAD") == before  # checking never merges


def test_check_names_the_first_reason_it_cannot_update_and_never_raises(updates, repos):
    publish(repos, "Nicer captions")
    (repos.copy / "notes.txt").write_text("mine\n")  # untracked files are fine
    assert updates.check(repos.copy)["problem"] is None

    (repos.copy / "backend/app.py").write_text("edited here\n")
    found = updates.check(repos.copy)
    assert "changed on this computer" in found["problem"]
    assert (found["can_update"], found["behind"]) == (True, 1)  # filled as far as git can tell

    git(repos.copy, "commit", "-qam", "Mine")
    assert "aren't on GitHub" in updates.check(repos.copy)["problem"]

    git(repos.copy, "checkout", "-q", "-b", "experiment")
    assert "doesn't follow a branch" in updates.check(repos.copy)["problem"]

    shutil.rmtree(repos.origin)
    found = updates.check(repos.copy)
    assert "Couldn't reach GitHub" in found["problem"]
    assert found["can_update"] is True
    assert found["version"] == git(repos.copy, "rev-parse", "--short", "HEAD")


def test_check_does_not_offer_a_version_that_failed_until_a_newer_one_appears(updates, repos):
    failed = publish(repos, "Broken version")
    assert updates.check(repos.copy, failed="0" * 40)["problem"] is None
    assert "went back" in updates.check(repos.copy, failed=failed)["problem"]

    publish(repos, "Fixed version")
    found = updates.check(repos.copy, failed=failed)
    assert (found["problem"], found["behind"]) == (None, 2)


def test_a_copy_without_git_cannot_update_and_runs_no_git(updates, tmp_path, monkeypatch):
    # macOS opens an "install developer tools" dialog when git is missing.
    ran = []

    def no_programs(*args, **kwargs):
        ran.append(args)
        raise FileNotFoundError("no programs in this test")

    monkeypatch.setattr(subprocess, "Popen", no_programs)
    (tmp_path / "backend").mkdir()  # the files of a ZIP copy, no .git
    found = updates.check(tmp_path)
    assert ran == []
    assert set(found) == KEYS
    assert {k: found[k] for k in ("can_update", "version", "version_date", "behind", "changes")} == {
        "can_update": False, "version": None, "version_date": None, "behind": 0, "changes": []}
    assert "downloaded as a ZIP" in found["problem"]


def test_apply_fast_forwards_and_rebuilds_the_pages_only_when_they_changed(
        updates, repos, monkeypatch):
    ran = record_tools(updates, monkeypatch)
    new = publish(repos, "Faster renders")
    git(repos.copy, "fetch", "-q")  # `check` fetched just before; apply needs no network
    assert (updates.head(repos.copy), updates.upstream(repos.copy)) == (
        git(repos.copy, "rev-parse", "HEAD"), new)
    updates.apply(repos.copy)
    assert git(repos.copy, "rev-parse", "HEAD") == new
    assert ran == [("uv_sync", repos.copy)]

    ran.clear()
    new = publish(repos, "New settings page", path="frontend/page.txt")
    git(repos.copy, "fetch", "-q")
    shutil.rmtree(repos.origin)  # proves apply never goes to GitHub (no `git pull`)
    updates.apply(repos.copy)
    assert git(repos.copy, "rev-parse", "HEAD") == new
    assert (repos.copy / "frontend/page.txt").read_text() == "New settings page\n"
    assert sorted(ran) == [("build_frontend", repos.copy), ("uv_sync", repos.copy)]


def test_apply_never_merges_over_local_work(updates, repos, monkeypatch):
    ran = record_tools(updates, monkeypatch)
    publish(repos, "From GitHub")
    (repos.copy / "backend/app.py").write_text("mine\n")
    git(repos.copy, "commit", "-qam", "Mine")
    git(repos.copy, "fetch", "-q")
    with pytest.raises(updates.UpdateFailed):  # a plain sentence for the launcher, no traceback
        updates.apply(repos.copy)
    assert git(repos.copy, "log", "-1", "--format=%s") == "Mine"
    assert ran == []


@pytest.mark.parametrize("changed", [False, True])
def test_rollback_keeps_local_files_and_refuses_to_move_new_commits(updates, repos, monkeypatch, changed):
    ran = record_tools(updates, monkeypatch)
    old = git(repos.copy, "rev-parse", "HEAD")
    installed = publish(repos, "Broken version")
    git(repos.copy, "fetch", "-q")
    git(repos.copy, "merge", "-q", "--ff-only", "@{u}")
    (repos.copy / "notes.txt").write_text("mine\n")

    if changed:
        (repos.copy / "backend/app.py").write_text("A local commit\n")
        git(repos.copy, "commit", "-qam", "A local commit")
        local = git(repos.copy, "rev-parse", "HEAD")
        with pytest.raises(updates.UpdateFailed, match="this copy changed while it was updating"):
            updates.rollback(repos.copy, old, installed)
        assert git(repos.copy, "rev-parse", "HEAD") == local
        assert ran == []
    else:
        updates.rollback(repos.copy, old, installed)
        assert git(repos.copy, "rev-parse", "HEAD") == old
        assert (repos.copy / "backend/app.py").read_text() == "First version\n"
        assert sorted(ran) == [("build_frontend", repos.copy), ("uv_sync", repos.copy)]
    assert (repos.copy / "notes.txt").read_text() == "mine\n"


@pytest.mark.skipif(os.name == "nt", reason="the fake tools are shell scripts")
def test_uv_and_pnpm_run_in_their_folders_and_fail_with_a_plain_sentence(
        updates, tmp_path, monkeypatch):
    repo = tmp_path / "copy"
    (repo / "backend").mkdir(parents=True)
    (repo / "frontend").mkdir()
    tools, log = tmp_path / "bin", tmp_path / "tools.log"
    tools.mkdir()

    def fake_tool(name: str, exit_code: int = 0) -> Path:
        path = tools / name
        path.write_text(f'#!/bin/sh\necho "{name} $* in $(pwd -P)" >> "{log}"\nexit {exit_code}\n')
        path.chmod(0o755)
        return path

    monkeypatch.setenv("UV", str(fake_tool("uv")))  # `uv run` sets UV (decision 4)
    fake_tool("pnpm")
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    updates.uv_sync(repo)
    updates.build_frontend(repo)
    assert log.read_text().splitlines() == [
        f"uv sync --frozen in {repo / 'backend'}",  # --frozen: uv.lock is never rewritten
        f"pnpm install --frozen-lockfile in {repo / 'frontend'}",
        f"pnpm build in {repo / 'frontend'}",
    ]

    fake_tool("pnpm", exit_code=1)
    fake_tool("uv", exit_code=1)
    for step in (updates.uv_sync, updates.build_frontend):
        with pytest.raises(updates.UpdateFailed):
            step(repo)

    monkeypatch.delenv("UV")
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    for step in (updates.uv_sync, updates.build_frontend):
        with pytest.raises(updates.UpdateFailed):
            step(repo)


def test_the_launcher_loads_no_third_party_package():
    # On Windows `uv sync` cannot replace a .pyd that the running launcher has loaded.
    probe = ("import sys, app.__main__, app.updates; "
             "print(sorted({m.split('.')[0] for m in sys.modules} & {'pydantic', "
             "'pydantic_settings', 'uvicorn', 'fastapi', 'starlette', 'sqlmodel', 'sqlalchemy'}))")
    done = subprocess.run([sys.executable, "-c", probe], cwd=REPO / "backend",
                          capture_output=True, text=True)
    assert (done.returncode, done.stdout.strip()) == (0, "[]"), done.stderr


def test_server_startup_failure_is_not_a_restart(tmp_path, monkeypatch):
    from app import serve

    monkeypatch.setattr(serve, "Config", lambda: make_config(tmp_path))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        monkeypatch.setenv("SHORTSMITH_PORT", str(listener.getsockname()[1]))
        with pytest.raises(SystemExit) as error:
            serve.main()
    assert error.value.code == 1


def test_install_or_build_timeout_fails_the_update(updates, tmp_path, monkeypatch):
    def hung(command, *, timeout, **_kwargs):
        assert timeout == 600
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(subprocess, "run", hung)
    with pytest.raises(updates.UpdateFailed, match="Building did not finish"):
        updates._run(["pnpm", "build"], tmp_path, "Building did not finish.")


def test_git_disables_credential_manager_prompts(updates, tmp_path, monkeypatch):
    def git_run(_command, *, env, **_kwargs):
        assert env["GCM_INTERACTIVE"] == "never"
        return SimpleNamespace(stdout="")

    monkeypatch.setenv("GCM_INTERACTIVE", "always")
    monkeypatch.setattr(subprocess, "run", git_run)
    updates._git(tmp_path, "fetch")


# The launcher's fake server: it notes each start, then exits with the next code from the list.
CHILD = """
import json, os, sys
state = os.environ["FAKE_CHILD_STATE"]
with open(state) as f:
    data = json.load(f)
data["runs"].append({"open_browser": "--open-browser" in sys.argv,
                     "update_failed": os.environ.get("UPDATE_FAILED")})
with open(state, "w") as f:
    json.dump(data, f)
sys.exit(data["codes"][len(data["runs"]) - 1] if len(data["runs"]) <= len(data["codes"]) else 7)
"""


class Runaway(BaseException):
    """Stops a launcher that loops instead of hanging the test run."""


def launch(updates, tmp_path, monkeypatch, codes, apply_error=None, rollback_error=None,
           head_after_apply="new-sha"):
    import app.__main__ as launcher

    state = tmp_path / "child.json"
    state.write_text(json.dumps({"codes": codes, "runs": []}))
    monkeypatch.setenv("FAKE_CHILD_STATE", str(state))
    monkeypatch.delenv("UPDATE_FAILED", raising=False)
    calls: list[tuple] = []

    def fake(name, error):
        def record(*args, **kwargs):
            calls.append((name, *args, *kwargs.values()))
            if len(calls) > 6:
                raise Runaway(calls)
            if error is not None:
                raise error
        return record

    def head(_repo):
        if not calls:
            return "old-sha"
        if head_after_apply is None:
            raise updates.UpdateFailed("Git could not read HEAD.")
        return head_after_apply

    monkeypatch.setattr(updates, "head", head)
    monkeypatch.setattr(updates, "upstream", lambda repo: "new-sha")
    monkeypatch.setattr(updates, "apply", fake("apply", apply_error))
    monkeypatch.setattr(updates, "rollback", fake("rollback", rollback_error))
    code = launcher.run([sys.executable, "-c", CHILD], tmp_path / "repo")
    return code, json.loads(state.read_text())["runs"], calls


def test_launcher_starts_again_on_restart_and_stops_on_anything_else(
        updates, tmp_path, monkeypatch):
    code, runs, calls = launch(updates, tmp_path, monkeypatch, [3, 3, 0])
    assert code == 0 and calls == []
    assert [r["open_browser"] for r in runs] == [True, False, False]  # one browser tab only
    assert [r["update_failed"] for r in runs] == [None, None, None]

    code, runs, calls = launch(updates, tmp_path, monkeypatch, [1])
    assert (code, len(runs), calls) == (1, 1, [])


def test_launcher_updates_between_runs(updates, tmp_path, monkeypatch):
    code, runs, calls = launch(updates, tmp_path, monkeypatch, [4, 0])
    assert code == 0
    assert calls == [("apply", tmp_path / "repo")]
    assert [(r["open_browser"], r["update_failed"]) for r in runs] == [(True, None), (False, None)]


def test_launcher_goes_back_when_the_new_version_does_not_start(
        updates, tmp_path, monkeypatch, capsys):
    # The old version then fails too: return its code, no second rollback, no loop.
    code, runs, calls = launch(updates, tmp_path, monkeypatch, [4, 1, 1])
    assert code == 1
    repo = tmp_path / "repo"
    assert calls == [("apply", repo), ("rollback", repo, "old-sha", "new-sha")]
    assert [r["update_failed"] for r in runs] == [None, None, "new-sha"]
    assert "going back to the one before" in capsys.readouterr().out


@pytest.mark.parametrize("head_after_apply, rollback_fails", [("new-sha", False), ("new-sha", True), (None, False)])
def test_launcher_goes_back_and_starts_again_when_an_update_step_fails(
        updates, tmp_path, monkeypatch, capsys, head_after_apply, rollback_fails):
    code, runs, calls = launch(
        updates, tmp_path, monkeypatch, [4, 0],
        apply_error=updates.UpdateFailed("Installing the new version did not finish."),
        rollback_error=updates.UpdateFailed("Going back did not finish.") if rollback_fails
        else None,
        head_after_apply=head_after_apply,
    )
    assert code == 0
    repo = tmp_path / "repo"
    assert calls == [("apply", repo), ("rollback", repo, "old-sha", "new-sha")]
    assert [r["update_failed"] for r in runs] == [None, "new-sha"]
    out = capsys.readouterr().out
    assert "Installing the new version did not finish." in out
    assert ("Going back did not finish." in out) is rollback_fails


def test_launcher_does_not_rollback_an_update_refused_before_merge(updates, tmp_path, monkeypatch, capsys):
    code, runs, calls = launch(
        updates, tmp_path, monkeypatch, [4, 0],
        apply_error=updates.UpdateFailed("Shortsmith will not update over local changes."),
        head_after_apply="old-sha",
    )
    assert code == 0
    assert calls == [("apply", tmp_path / "repo")]
    assert [r["update_failed"] for r in runs] == [None, None]
    assert "will not update over local changes" in capsys.readouterr().out
