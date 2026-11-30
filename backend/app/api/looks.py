"""Look pictures: make one, and what the next one costs (docs/16-look-pictures.md).

The recipe may not exist yet (the new-recipe form), so the request
carries the words itself and the server keeps no draft: each make
writes a new file and returns its key. Every refusal is a 409 with one
plain sentence, checked in the order the plan fixes; a picture paid
for but never delivered is still recorded by the make itself.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session

from app import costs, db, looks
from app.api.pipelines import _get_or_404
from app.api.settings import _chosen
from app.assets import usable_picture_key
from app.db import get_session
from app.pipeline import _plain_message
from app.storage import Storage

router = APIRouter()

_NOT_FOUND = "That picture could not be found. Make a new one."


class LookIn(BaseModel):
    kind: Literal["setting", "cast"]
    art_style: str
    words: str = ""
    change: str = ""
    from_key: str | None = None
    pipeline_id: int | None = None


@router.post("/looks", status_code=201)
async def create_look(
    body: LookIn, request: Request, session: Session = Depends(get_session)
) -> dict:
    # The checks stop at the first that fails (docs/16, Manager decision 4).
    pipeline = (
        _get_or_404(session, body.pipeline_id) if body.pipeline_id is not None else None
    )
    if not body.art_style.strip():
        raise HTTPException(409, "Describe how the videos should look first.")
    # Given means not None: only null or omission asks for a new picture.
    if body.change.strip() and body.from_key is None:
        raise HTTPException(409, _NOT_FOUND)
    if body.from_key is not None and not body.change.strip():
        raise HTTPException(409, "Say what to change first.")
    settings = db.get_settings(session).model_copy()
    storage = Storage(request.app.state.config.media_dir)
    references: list[bytes] = []
    if body.from_key is not None:
        if not looks.is_look_key(body.from_key):
            raise HTTPException(409, _NOT_FOUND)
        if usable_picture_key(body.from_key, settings.practice_mode) is None:
            raise HTTPException(
                409,
                "That is a practice picture. Make a new one with practice mode off.",
            )
        if not storage.exists(body.from_key):
            raise HTTPException(409, _NOT_FOUND)
        references = [storage.path(body.from_key).read_bytes()]
    try:
        key, event = await looks.make_look(
            session,
            kind=body.kind,
            art_style=body.art_style,
            words=body.words,
            change=body.change,
            references=references,
            pipeline=pipeline,
            settings=settings,
            config=request.app.state.config,
        )
    except costs.BudgetExceeded as exc:
        raise HTTPException(409, str(exc)) from None
    except Exception as exc:  # noqa: BLE001 — unpriced model or the provider, said plainly
        raise HTTPException(409, _plain_message(exc)) from None
    return {"key": key, "cost_usd": event.cost_usd}


@router.get("/looks/price")
def look_price(session: Session = Depends(get_session)) -> dict:
    settings = db.get_settings(session)
    try:
        usd: float | None = costs.estimate_image_usd(settings)
    except ValueError:
        usd = None
    return {
        "usd": usd,
        "model": settings.image_model,
        "name": _chosen(settings)["image"]["name"],
        "practice": settings.practice_mode,
    }
