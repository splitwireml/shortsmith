"""Characters and settings: CRUD under a recipe, plus making one aspect.

Making runs one paid call synchronously and returns the updated asset;
every refusal is a 409 with one plain sentence (docs/05-assets.md).
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from app import costs, db
from app.api.pipelines import _get_or_404
from app.assets import (
    GOOGLE_ONLY,
    characters_allowed,
    check_makeable,
    delete_asset,
    make_picture,
    make_voice,
)
from app.db import get_session
from app.models import Asset
from app.pipeline import _plain_message

router = APIRouter()


class AssetFields(BaseModel):
    """The editable text fields, shared by create and update."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1)
    role: str = ""
    description: str = ""
    appearance_prompt: str = ""
    style_prompt: str = ""
    voice_prompt: str = ""
    voice_gender: Literal["", "female", "male"] = ""
    voice_language: str = "en-US"


class AssetCreate(AssetFields):
    kind: Literal["character", "environment"]


class AssetUpdate(AssetFields):
    """A full edit. `kind` cannot change, so a kind sent back with the
    form is simply ignored."""

    active: bool = True


def _asset_or_404(session: Session, asset_id: int) -> Asset:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(404, "That character or setting could not be found.")
    return asset


@router.post("/pipelines/{pipeline_id}/assets", status_code=201)
def create_asset(
    pipeline_id: int, body: AssetCreate, session: Session = Depends(get_session)
) -> Asset:
    _get_or_404(session, pipeline_id)
    asset = Asset(pipeline_id=pipeline_id, **body.model_dump())
    session.add(asset)
    session.commit()
    session.refresh(asset)
    return asset


@router.put("/assets/{asset_id}")
def update_asset(
    asset_id: int, body: AssetUpdate, session: Session = Depends(get_session)
) -> Asset:
    asset = _asset_or_404(session, asset_id)
    for field, value in body.model_dump().items():
        setattr(asset, field, value)
    session.add(asset)
    session.commit()
    session.refresh(asset)
    return asset


@router.delete("/assets/{asset_id}")
async def remove_asset(
    asset_id: int, request: Request, session: Session = Depends(get_session)
) -> Response:
    asset = _asset_or_404(session, asset_id)
    await delete_asset(session, asset, config=request.app.state.config)
    return Response(status_code=204)


@router.post("/assets/{asset_id}/make/{aspect}")
async def make_aspect(
    asset_id: int,
    aspect: Literal["appearance", "style", "voice"],
    request: Request,
    session: Session = Depends(get_session),
) -> Asset:
    asset = _asset_or_404(session, asset_id)
    recipe = _get_or_404(session, asset.pipeline_id)  # a deleted recipe makes nothing
    settings = db.get_settings(session).model_copy()
    if not characters_allowed(settings):
        raise HTTPException(409, GOOGLE_ONLY)
    problem = check_makeable(asset, aspect)
    if problem is not None:
        raise HTTPException(409, problem)
    config = request.app.state.config
    try:
        if aspect == "voice":
            return await make_voice(
                session, asset, recipe=recipe, settings=settings, config=config
            )
        return await make_picture(
            session, asset, aspect, recipe=recipe, settings=settings, config=config
        )
    except costs.BudgetExceeded as exc:
        raise HTTPException(409, str(exc)) from None
    except Exception as exc:  # noqa: BLE001 — Google refused, said plainly
        raise HTTPException(409, _plain_message(exc)) from None
