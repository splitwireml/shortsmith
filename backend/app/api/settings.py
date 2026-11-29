"""The one Settings row: budgets, retention, practice mode, models (H3).

Secrets live in Config, never in Settings, so this route can return the
row as it is.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from app import costs
from app.db import get_session, get_settings
from app.models import Settings

router = APIRouter()

_ROLES = ("planner", "reviewer", "analyst", "helper")
_MEDIA_MODEL_FIELDS = ("video_model", "image_model", "voice_model")


class SettingsUpdate(BaseModel):
    """Any subset of the settings; read-only extras (id, created_at) are ignored."""

    model_config = ConfigDict(extra="ignore")

    monthly_budget_usd: float | None = None
    per_video_cap_usd: float | None = None
    retention_days: int | None = None
    max_storage_gb: float | None = None
    practice_mode: bool | None = None
    onboarding_done: bool | None = None
    auto_update: bool | None = None
    planner_model: str | None = None
    planner_effort: str | None = None
    reviewer_model: str | None = None
    reviewer_effort: str | None = None
    analyst_model: str | None = None
    analyst_effort: str | None = None
    helper_model: str | None = None
    helper_effort: str | None = None
    video_model: str | None = None
    image_model: str | None = None
    voice_model: str | None = None
    # OpenAI makes no video (Sora shut down), so it is no video provider.
    video_provider: Literal["google", "openrouter", "sunra"] | None = None
    image_provider: Literal["google", "openrouter", "sunra", "openai"] | None = None
    voice_provider: Literal["google", "openrouter", "sunra", "openai"] | None = None
    narrator_voice: str | None = Field(default=None, min_length=1)
    # Where each wording step runs (docs/14-agents-on-openrouter.md).
    planner_provider: Literal["google", "openrouter"] | None = None
    reviewer_provider: Literal["google", "openrouter"] | None = None
    analyst_provider: Literal["google", "openrouter"] | None = None
    helper_provider: Literal["google", "openrouter"] | None = None


@router.get("/settings")
def read_settings(session: Session = Depends(get_session)) -> Settings:
    return get_settings(session)


def _unknown_model(model: str) -> HTTPException:
    return HTTPException(
        422,
        f"Shortsmith does not know the model “{model}”. "
        "Check the model name under Advanced settings.",
    )


@router.put("/settings")
def update_settings(body: SettingsUpdate, session: Session = Depends(get_session)) -> Settings:
    # A null means "leave it alone"; nothing here can be emptied.
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    settings = get_settings(session)
    # Never save a model the ledger cannot price: an unpriced call
    # would otherwise fail after the money was spent. Which model suits
    # a role is the caller's choice. A wording step on OpenRouter is
    # billed what OpenRouter reports, so any id works there, maker first.
    # ponytail: no check that an id belongs to its provider; a wrong
    # one fails at the provider with its own message.
    for role in _ROLES:
        provider_field, model_field = f"{role}_provider", f"{role}_model"
        if provider_field not in data and model_field not in data:
            continue
        # The role as it will be after this save.
        provider = data.get(provider_field, getattr(settings, provider_field))
        model = data.get(model_field, getattr(settings, model_field))
        if provider == "openrouter":
            # Pydantic AI refuses an OpenRouter id without its maker, but only at run time.
            if "/" not in model:
                raise HTTPException(
                    422,
                    "OpenRouter needs the maker in front of the model name, such as "
                    f"“google/gemini-4-hydrogen”. Check “{model}” under Advanced settings.",
                )
        elif "/" in model:
            # The google/... twins are priced for OpenRouter; Google itself would refuse them.
            raise HTTPException(
                422,
                f"“{model}” is an OpenRouter name; Google takes the name without the maker "
                "in front, so check it under Advanced settings.",
            )
        elif model not in costs.PRICES:
            raise _unknown_model(model)
    for field in _MEDIA_MODEL_FIELDS:
        if field in data and data[field] not in costs.PRICES:
            raise _unknown_model(data[field])
    for field, value in data.items():
        setattr(settings, field, value)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return settings
