import asyncio
import logging

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from sqlmodel import Session

from app import scheduler, updates
from app.api import this_computer
from app.db import get_settings

router = APIRouter()
log = logging.getLogger(__name__)
_LOCAL_ONLY = [Depends(this_computer)]


def request_exit(app: FastAPI, code: int) -> None:
    app.state.exit_code = code
    server = getattr(app.state, "server", None)
    if server is not None:
        server.should_exit = True


async def _check(app: FastAPI) -> updates.UpdateInfo:
    config = app.state.config
    result = await asyncio.to_thread(updates.check, config.repo_dir, failed=config.update_failed)
    app.state.update = result
    return result


def _require_idle(app: FastAPI) -> None:
    with Session(app.state.engine) as session:
        if scheduler.busy(session):
            raise HTTPException(409, "A video is being made or uploaded right now. Try again when it's finished.")


@router.get("/updates")
async def read_update(request: Request) -> dict:
    return {**request.app.state.update, "started_at": request.app.state.started_at}


@router.post("/updates/check", dependencies=_LOCAL_ONLY)
async def check_update(request: Request) -> dict:
    await _check(request.app)
    return await read_update(request)


@router.post("/updates/apply", dependencies=_LOCAL_ONLY)
async def apply_update(request: Request) -> dict[str, bool]:
    app = request.app
    _require_idle(app)
    result = await _check(app)
    if result["problem"]:
        raise HTTPException(409, result["problem"])
    if result["behind"] == 0:
        raise HTTPException(409, "Shortsmith is already up to date.")
    # A video may have started while GitHub was being checked.
    _require_idle(app)
    request_exit(app, updates.UPDATE)
    return {"restarting": True}


@router.post("/restart", dependencies=_LOCAL_ONLY)
async def restart(request: Request) -> dict[str, bool]:
    _require_idle(request.app)
    request_exit(request.app, updates.RESTART)
    return {"restarting": True}


async def step(app: FastAPI) -> None:
    result = await _check(app)
    if app.state.exit_code is not None or result["behind"] == 0 or result["problem"]:
        return
    with Session(app.state.engine) as session:
        if get_settings(session).auto_update and not scheduler.busy(session):
            log.info("A new version of Shortsmith is ready. Updating and restarting.")
            request_exit(app, updates.UPDATE)


async def watch(app: FastAPI) -> None:
    await asyncio.sleep(10)
    while True:
        try:
            await step(app)
        except Exception:
            log.exception("The update check did not finish. Trying again in an hour.")
        await asyncio.sleep(3600)
