"""The one Settings row: budgets, retention, practice mode, models (H3).

Secrets live in Config, never in Settings, so this route can return the
row as it is.
"""

from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlmodel import Session

from app import costs
from app.catalog import google as google_catalog
from app.catalog import openai as openai_catalog
from app.catalog.rows import words
from app.db import get_session, get_settings
from app.models import Settings

router = APIRouter()

_ROLES = ("planner", "reviewer", "analyst", "helper")
_MEDIA_KINDS = ("video", "image", "voice")
_WHAT_IT_MAKES = {"video": "clip", "image": "picture", "voice": "speech"}  # else text
# Every provider; clips and the reviewer (who watches them) take fewer (docs/15).
_Provider = Literal["google", "openrouter", "sunra", "openai", "openai_compatible"]

Rate = Annotated[float, Field(ge=0, allow_inf_nan=False)]  # US dollars


class Rates(BaseModel):
    """What one model costs: the keys of costs.PRICES, plus two per second."""

    model_config = ConfigDict(extra="forbid")

    input_per_1m: Rate | None = None
    output_per_1m: Rate | None = None
    per_image: Rate | None = None
    audio_output_per_1m: Rate | None = None
    per_second: Rate | None = None  # a second of clip or speech
    per_second_by_resolution: Annotated[dict[str, Rate], Field(min_length=1)] | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> Self:
        # With no rate at all the model would be priced at nothing (Manager decision 18).
        if not self.model_dump(exclude_none=True):
            raise ValueError("a price needs at least one rate")
        return self


class ModelPrice(BaseModel):
    """One entry of the price store, Settings.model_prices (docs/15)."""

    model_config = ConfigDict(extra="forbid")

    rates: Rates
    name: str = ""
    price_text: str = ""
    source: Literal["list", "you"] = "you"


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
    # OpenAI and your own server make no video (Sora shut down).
    video_provider: Literal["google", "openrouter", "sunra"] | None = None
    image_provider: _Provider | None = None
    voice_provider: _Provider | None = None
    narrator_voice: str | None = Field(default=None, min_length=1)
    # Where each wording step runs (docs/14, docs/15). Only Google and OpenRouter
    # models can watch the video, so only they review it.
    planner_provider: _Provider | None = None
    reviewer_provider: Literal["google", "openrouter"] | None = None
    analyst_provider: _Provider | None = None
    helper_provider: _Provider | None = None
    # Merged into the price store per model id, never replacing all of it.
    model_prices: dict[Annotated[str, StringConstraints(min_length=1)], ModelPrice] | None = None


_SLOTS = (*_MEDIA_KINDS, *_ROLES)
_KIND = {"video": "video", "image": "image", "voice": "speech"}  # the wording steps: text


def _chosen(settings: Settings) -> dict:
    """What the closed picker rows show, per slot: {name, price_text, rates}
    (docs/15, Manager decisions 29 and 36). The price is the one the ledger
    uses: when the model is in the hand-checked table, its price (in the
    built-in row's form where there is one, as with Google's clips), and a
    price-store entry for the same id does not change it; otherwise the
    entry's rates and text. The name comes from the entry, else the built-in
    row, else the id. Read-only, never saved."""
    chosen = {}
    for slot in _SLOTS:
        provider = getattr(settings, f"{slot}_provider")
        model = getattr(settings, f"{slot}_model")
        entry = settings.model_prices.get(model) or {}
        kind = _KIND.get(slot, "text")
        if provider == "google":
            built_ins = google_catalog.rows(kind)
        elif provider == "openai":
            built_ins = openai_catalog.table(kind)
        else:
            built_ins = []
        built_in = next((row for row in built_ins if row["id"] == model), None) or {}
        if model in costs.PRICES:
            rates = built_in.get("rates") or costs.PRICES[model]
            price_text = built_in.get("price_text") or words(rates)
        else:
            rates = entry.get("rates") or built_in.get("rates")
            price_text = (
                entry.get("price_text")
                or built_in.get("price_text")
                or (words(rates) if rates else "")
            )
        chosen[slot] = {
            "name": entry.get("name") or built_in.get("name") or model,
            "price_text": price_text,
            "rates": rates,
        }
    return chosen


def _answer(settings: Settings) -> dict:
    return {**settings.model_dump(mode="json"), "chosen": _chosen(settings)}


@router.get("/settings")
def read_settings(session: Session = Depends(get_session)) -> dict:
    return _answer(get_settings(session))


@router.put("/settings")
def update_settings(body: SettingsUpdate, session: Session = Depends(get_session)) -> dict:
    # A null means "leave it alone"; nothing here can be emptied.
    data = body.model_dump(exclude_unset=True, exclude_none=True, exclude={"model_prices"})
    settings = get_settings(session)
    new_prices = {
        model: price.model_dump(exclude_none=True)
        for model, price in (body.model_prices or {}).items()
    }
    prices = {**settings.model_prices, **new_prices}
    # Never save a model the ledger cannot price: an unpriced call
    # would otherwise fail after the money was spent. Which model suits
    # a slot is the caller's choice. A wording step on OpenRouter is
    # billed what OpenRouter reports, so any id works there, maker first.
    # ponytail: no check that an id belongs to its provider; a wrong
    # one fails at the provider with its own message.
    for slot in (*_ROLES, *_MEDIA_KINDS):
        provider_field, model_field = f"{slot}_provider", f"{slot}_model"
        # The slot as it will be after this save.
        provider = data.get(provider_field, getattr(settings, provider_field))
        model = data.get(model_field, getattr(settings, model_field))
        if provider_field not in data and model_field not in data and model not in new_prices:
            continue
        if slot in _ROLES and provider == "openrouter":
            # Pydantic AI refuses an OpenRouter id without its maker, but only at run time.
            if "/" not in model:
                raise HTTPException(
                    422,
                    "OpenRouter needs the maker in front of the model name, such as "
                    f"“google/gemini-4-hydrogen”. Check “{model}” under AI models.",
                )
        elif slot in _ROLES and provider == "google" and "/" in model:
            # The google/... twins are priced for OpenRouter; Google itself would refuse them.
            raise HTTPException(
                422,
                f"“{model}” is an OpenRouter name; Google takes the name without the maker "
                "in front, so check it under AI models.",
            )
        elif not costs.can_price(slot, costs.rates_for(model, prices) or {}):
            raise HTTPException(
                422,
                f"Shortsmith has no {_WHAT_IT_MAKES.get(slot, 'text')} price for “{model}”. "
                "Pick the model from the list under AI models.",
            )
    if new_prices:
        settings.model_prices = prices
    for field, value in data.items():
        setattr(settings, field, value)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return _answer(settings)
