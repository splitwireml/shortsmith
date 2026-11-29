"""Start Shortsmith and handle restarts between server processes."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from app import updates

REPO_ROOT = Path(__file__).resolve().parents[2]


def _go_back(repo: Path, old: str, installed: str) -> None:
    try:
        updates.rollback(repo, old, installed)
    except updates.UpdateFailed as exc:
        print(exc, flush=True)


def run(child: list[str], repo: Path) -> int:
    env = os.environ.copy()
    # ponytail: the failed version is remembered only until the launcher stops.
    env.pop("UPDATE_FAILED", None)
    command = [*child, "--open-browser"]
    after_update: tuple[str, str] | None = None
    while True:
        started = time.monotonic()
        with subprocess.Popen(command, env=env) as process:
            try:
                code = process.wait()
            except KeyboardInterrupt:
                return process.wait()  # the child got Ctrl+C too
        command = child

        # ponytail: only a crash in the first minute counts as a broken start.
        if after_update and code not in (0, updates.RESTART, updates.UPDATE) and time.monotonic() - started < 60:
            old, target = after_update
            print("The new version did not start; going back to the one before.", flush=True)
            env["UPDATE_FAILED"] = target
            _go_back(repo, old, target)
            after_update = None
            continue
        after_update = None

        if code == updates.RESTART:
            continue
        if code != updates.UPDATE:
            return code

        try:
            old = updates.head(repo)
            target = updates.upstream(repo)
        except updates.UpdateFailed as exc:
            print(exc, flush=True)
            continue
        try:
            updates.apply(repo)
        except updates.UpdateFailed as exc:
            print(exc, flush=True)
            try:
                if updates.head(repo) == old:
                    continue
            except updates.UpdateFailed:
                pass  # An unreadable HEAD does not prove the merge was refused.
            env["UPDATE_FAILED"] = target
            _go_back(repo, old, target)
        else:
            after_update = (old, target)


def main() -> None:
    if not (REPO_ROOT / "frontend" / "build" / "index.html").is_file():
        if shutil.which("node") is None or shutil.which("pnpm") is None:
            print(
                "The app's pages still need building, but Node or pnpm was not found on this "
                "computer. Install them, then start Shortsmith again."
            )
        else:
            print("Building the app's pages (first start only)…", flush=True)
            try:
                updates.build_frontend(REPO_ROOT)
            except updates.UpdateFailed:
                print(
                    "Building the app's pages did not finish, so Shortsmith is starting without "
                    "them. Fix the messages above, then start Shortsmith again."
                )
    # ponytail: a changed launcher takes effect the next time Shortsmith is fully started.
    sys.exit(run([sys.executable, "-m", "app.serve"], REPO_ROOT))


if __name__ == "__main__":
    main()
