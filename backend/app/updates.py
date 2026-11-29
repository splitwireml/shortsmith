"""Git checks and update steps, shared by the server and the launcher."""

import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

RESTART = 3
UPDATE = 4

_FETCH = "Couldn't reach GitHub to check for updates. Shortsmith tries again every hour."
_NO_UPSTREAM = "This copy doesn't follow a branch on GitHub, so it can't update itself."
_DIRTY = "Some of Shortsmith's files were changed on this computer, so it won't update over them."
_AHEAD = "This copy has changes that aren't on GitHub yet, so it won't update over them."
_FAILED = (
    "The last update didn't start, so Shortsmith went back to the version before. "
    "It will try again when a newer version comes out."
)
_ZIP = (
    "This copy was downloaded as a ZIP, so it can't update itself. "
    "The README explains how to update it."
)
_UNKNOWN = "Shortsmith couldn't check this copy for updates."
_STATUS = ("status", "--porcelain", "--untracked-files=no")


class UpdateFailed(Exception):
    pass


class UpdateInfo(TypedDict):
    can_update: bool | None
    version: str | None
    version_date: str | None
    behind: int
    changes: list[str]
    problem: str | None
    checked_at: str | None


def empty_info() -> UpdateInfo:
    return UpdateInfo(
        can_update=None, version=None, version_date=None, behind=0,
        changes=[], problem=None, checked_at=None,
    )


def _git(repo: Path, *args: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True,
            stdin=subprocess.DEVNULL, timeout=60, text=True, encoding="utf-8", errors="replace",
            env={
                **os.environ,
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_SSH_COMMAND": "ssh -o BatchMode=yes",
                "GCM_INTERACTIVE": "never",
            },
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        raise UpdateFailed(f"Git could not finish the {args[0]} step.") from None


def _read(repo: Path, *args: str) -> str | None:
    try:
        return _git(repo, *args)
    except UpdateFailed:
        return None


def head(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD")


def upstream(repo: Path) -> str:
    return _git(repo, "rev-parse", "@{u}")


def check(repo: Path, failed: str = "") -> UpdateInfo:
    info = empty_info()
    info["checked_at"] = datetime.now(UTC).isoformat()
    try:
        info["can_update"] = (repo / ".git").exists()
    except OSError:
        info["problem"] = _UNKNOWN
        return info
    if not info["can_update"]:
        info["problem"] = _ZIP
        return info

    fetched = _read(repo, "fetch") is not None
    info["version"] = _read(repo, "rev-parse", "--short", "HEAD")
    info["version_date"] = _read(repo, "log", "-1", "--format=%cI")
    target = _read(repo, "rev-parse", "@{u}")
    dirty = _read(repo, *_STATUS)
    ahead = None
    if target:
        behind = _read(repo, "rev-list", "--count", "HEAD..@{u}")
        ahead = _read(repo, "rev-list", "--count", "@{u}..HEAD")
        info["behind"] = int(behind) if behind and behind.isdecimal() else 0
        info["changes"] = (_read(repo, "log", "-5", "--format=%s", "HEAD..@{u}") or "").splitlines()

    if not fetched:
        info["problem"] = _FETCH
    elif not target:
        info["problem"] = _NO_UPSTREAM
    elif dirty:
        info["problem"] = _DIRTY
    elif ahead and ahead != "0":
        info["problem"] = _AHEAD
    elif target == failed:
        info["problem"] = _FAILED
    elif dirty is None or ahead is None:
        info["problem"] = _UNKNOWN
    return info


def _run(command: list[str], folder: Path, problem: str) -> None:
    try:
        # ponytail: give each install or build command 10 minutes before giving up.
        subprocess.run(command, cwd=folder, check=True, stdin=subprocess.DEVNULL, timeout=600)
    except (OSError, subprocess.SubprocessError):
        raise UpdateFailed(problem) from None


def uv_sync(repo: Path) -> None:
    uv = os.environ.get("UV") or shutil.which("uv")
    if uv is None:
        raise UpdateFailed("Shortsmith could not find uv on this computer.")
    _run([uv, "sync", "--frozen"], repo / "backend", "Installing the Python dependencies did not finish.")


def build_frontend(repo: Path) -> None:
    # The full path matters on Windows, where pnpm is a .cmd file.
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise UpdateFailed("Shortsmith could not find pnpm on this computer.")
    frontend = repo / "frontend"
    _run([pnpm, "install", "--frozen-lockfile"], frontend, "Installing the app's pages did not finish.")
    _run([pnpm, "build"], frontend, "Building the app's pages did not finish.")


def apply(repo: Path) -> None:
    old = head(repo)
    # The checkout may have changed since the server checked it.
    if _git(repo, *_STATUS):
        raise UpdateFailed(_DIRTY)
    if _git(repo, "rev-list", "--count", "@{u}..HEAD") != "0":
        raise UpdateFailed(_AHEAD)
    _git(repo, "merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", "@{u}")
    uv_sync(repo)
    if _git(repo, "diff", "--name-only", old, "HEAD", "--", "frontend/"):
        build_frontend(repo)


def rollback(repo: Path, old: str, installed: str) -> None:
    if head(repo) != installed:
        raise UpdateFailed(
            "Shortsmith didn't go back to the version before, because this copy changed while it was updating."
        )
    _git(repo, "reset", "--keep", old)
    uv_sync(repo)
    build_frontend(repo)
