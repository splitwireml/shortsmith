import asyncio
import inspect
import os
import shlex
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic_ai import models as ai_models
from sqlmodel import Session

os.environ["PYDANTIC_AI_NO_BANNER"] = "1"
ai_models.ALLOW_MODEL_REQUESTS = False  # a real text-model request raises instead of costing money

REPO = Path(__file__).resolve().parents[2]
FAKE_GEMINI_KEY = "test-gemini-key-must-never-leak"

# Hard guard: no test may read the owner's secrets or real data, or reach the network.
_FORBIDDEN = [os.path.normpath(REPO / name) for name in (".env", "credentials.json", "data")]
_LOCAL_HOSTS = {None, "", "localhost", "127.0.0.1", "::1", b"localhost", b"127.0.0.1"}


def _forbidden(path) -> bool:
    if isinstance(path, int) or path is None:
        return False
    p = os.path.normpath(os.path.abspath(os.fsdecode(path)))
    return any(p == f or p.startswith(f + os.sep) for f in _FORBIDDEN)


def _inside_repo(folder) -> bool:
    p, repo = os.path.realpath(os.fsdecode(folder)), os.path.realpath(REPO)
    return p == repo or p.startswith(repo + os.sep)


def _repo_tool(args, cwd) -> tuple[str, str] | None:
    """U1 decision 13: (program, folder) when git, uv or pnpm would act on the real repo."""
    words = (shlex.split(args, posix=False) if isinstance(args, str)
             else [os.fsdecode(a) for a in args])
    words = [w.strip('"') for w in words]
    if len(words) > 2 and words[1] == "-c" and Path(words[0]).stem in ("sh", "bash", "zsh"):
        words = shlex.split(words[2])  # shell=True: look at the command it runs
    program = Path(words[0]).stem.lower() if words else ""
    if program not in ("git", "uv", "pnpm"):
        return None
    folder = os.fsdecode(cwd) if cwd is not None else os.getcwd()
    for flag, value in zip(words, words[1:]):
        if program == "git" and flag == "-C":
            folder = os.path.join(folder, value)  # git joins each -C onto the last
    return (program, folder) if _inside_repo(folder) else None


def _guard(event: str, args: tuple) -> None:
    if event in ("open", "sqlite3.connect") and args and _forbidden(args[0]):
        raise PermissionError(f"Test touched a real secret/data path: {args[0]}")
    # os.replace raises "os.rename" (src, dst, ...): saving keys must never land on the real .env.
    if event == "os.rename" and any(_forbidden(a) for a in args[:2]):
        raise PermissionError(f"Test renamed a real secret/data path: {args[0]} -> {args[1]}")
    if event == "socket.getaddrinfo" and args[0] not in _LOCAL_HOSTS:
        raise ConnectionError(f"Test tried to reach the network: {args[0]}")
    if event == "socket.connect" and isinstance(args[1], tuple) and args[1][0] not in _LOCAL_HOSTS:
        raise ConnectionError(f"Test tried to reach the network: {args[1]}")
    # U1: never git, uv or pnpm in the real repo (Popen's args: executable, args, cwd, env).
    if event == "subprocess.Popen" and (found := _repo_tool(args[1], args[2])):
        raise PermissionError(f"Test ran {found[0]} in the real repo: {found[1]}")


sys.addaudithook(_guard)


def make_config(data_dir: Path, gemini_api_key: str = FAKE_GEMINI_KEY, **fields):
    from app.config import Config

    # Doc is silent on Config's shape: pydantic-settings class `Config` with these two fields.
    # S3: `run_worker=False` keeps the background loop off so tests drive every step themselves
    # (start-up recovery still runs). Until Config has the field, extra="ignore" drops it.
    # S5: `frontend_dir` is the built SPA FastAPI serves; by default tests point it at a folder
    # that does not exist, so no test depends on whether frontend/build was built.
    # Provider keys stay empty unless a test passes one, so a developer's shell
    # variables never reach a test (docs/08-providers.md, Manager decisions P1).
    # K1: keys saved in Settings go to a .env inside the temp folder, never the owner's.
    # U1: `repo_dir` is a temp folder with no .git, so no test checks or updates the real repo.
    # Y1 decision 3: the Google sign-in details start empty and `credentials.json` lives in the
    # temp folder, so neither the owner's file nor a developer's shell variables reach a test.
    fields = {
        "repo_dir": data_dir / "repo",
        "run_worker": False,
        "env_path": data_dir / ".env",
        "credentials_path": data_dir / "credentials.json",
        "frontend_dir": data_dir / "no-frontend-build",
        "openrouter_api_key": "",
        "sunra_api_key": "",
        "openai_api_key": "",
        # M1/M2 decision 4: your own server starts with no address and no key, and a shell
        # OPENAI_BASE_URL never becomes its address in a test.
        "openai_base_url": "https://api.openai.com/v1",
        "openai_compatible_base_url": "",
        "openai_compatible_api_key": "",
        "google_client_id": "",
        "google_client_secret": "",
        **fields,
    }
    return Config(_env_file=None, gemini_api_key=gemini_api_key, data_dir=data_dir, **fields)


def call(fn, *args, **kwargs):
    """Run a worker-loop step whether it was written sync or async."""
    result = fn(*args, **kwargs)
    return asyncio.run(result) if inspect.iscoroutine(result) else result


@pytest.fixture
def config(tmp_path):
    return make_config(tmp_path)


@pytest.fixture
def client(config):
    from app.main import create_app  # doc is silent: app factory taking the Config

    with TestClient(create_app(config)) as c:
        yield c


@pytest.fixture
def session(config):
    """A session on the app's database, set up the way the app sets it up."""
    from app.db import init_db, make_engine

    engine = make_engine(config)
    init_db(engine)
    with Session(engine) as s:
        yield s
    engine.dispose()
