"""Sunra's public list and price cards (docs/15 "Model lists", decision 14; research §B).

One list call has every model; its kinds come from endpoint names. Each media model's
price is the `display` text of a public price card, fetched alongside the list.
"""

import asyncio
import re

import httpx

from app.catalog.rows import CONFIRM_UNITS, having, row
from app.config import Config

BASE = "https://api.sunra.ai/v1"
# A model has a kind when it has one of these endpoints; its price card is its first one,
# in this order. Other endpoint names count for nothing.
ENDPOINTS = {
    "video": ("text-to-video", "image-to-video", "reference-to-video"),
    "image": ("text-to-image", "image-editing", "image-to-image", "edit"),
    "speech": ("text-to-speech",),
}
NOTE = ("Shortsmith sends the usual fields (prompt, 9:16, length, size). "
        "This model may want others.")
# The words that put a price in a unit Shortsmith counts.
_UNIT_WORDS = {
    "per_second": r"sec(?:ond)?s?",
    "per_minute": r"min(?:ute)?s?",
    "per_image": r"(?:image|picture)s?",
}
# The units one figure may be in to become a rate, per kind.
_RATE_UNITS = {
    "video": ("per_second",),
    "image": ("per_image",),
    "speech": ("per_second", "per_minute"),
}


def _priced_in(unit: str) -> str:
    """A figure or a range together with its unit: "$0.42/sec", "$0.08 per requested
    second", "$0.157-$0.627/sec". "$0.30 per clip (up to 5 seconds)" is not per second."""
    return (r"\$(\d+(?:\.\d+)?)(?:\s*[-–]\s*\$?(\d+(?:\.\d+)?))?"
            rf"\s*(?:/|per)\s*(?:requested\s+)?{_UNIT_WORDS[unit]}\b")


async def models(kind: str, config: Config, http: httpx.AsyncClient) -> list[dict]:
    # One call for all of them: a page is only 10 by default.
    response = await http.get(f"{BASE}/models", params={"limit": 10000})
    response.raise_for_status()
    found = response.json()["data"]
    if kind == "text":
        # ponytail: Sunra publishes no text-model prices; each is confirmed per 1M tokens.
        return [_row(model, "text") for model in found
                if (model.get("metadata") or {}).get("is_llm")
                and "chat/completions" in _endpoints(model)]
    media = [(model, first) for model in found
             if (first := next((e for e in ENDPOINTS[kind] if e in _endpoints(model)), None))]
    at_most_8 = asyncio.Semaphore(8)
    displays = await asyncio.gather(*(_display(http, at_most_8, model["id"], endpoint)
                                      for model, endpoint in media))
    return [_row(model, kind, display) for (model, _), display in zip(media, displays)]


def _endpoints(model: dict) -> list[str]:
    return [endpoint.get("name") for endpoint in model.get("endpoints") or []]


async def _display(http: httpx.AsyncClient, gate: asyncio.Semaphore, model_id: str,
                   endpoint: str) -> str:
    """The card's price text, or "" when it cannot be had: the row is then confirmed, with
    no `problem`. `model_id` is the `model_…` id, not the alias."""
    # ponytail: one card per model, its first endpoint; others may cost more, and Sunra's
    # own `units` cost still wins in the ledger.
    async with gate:
        try:
            response = await http.get(f"{BASE}/pricing/model/{model_id}/endpoint/{endpoint}")
            response.raise_for_status()
            return str(response.json()["display"] or "")
        except (httpx.HTTPError, ValueError, LookupError, TypeError):
            return ""


def _row(model: dict, kind: str, display: str = "") -> dict:
    alias = model["alias"]  # the id Shortsmith sends
    maker = alias.split("/")[0]
    endpoints = _endpoints(model)
    abilities = []
    if kind == "video":
        abilities = having(start_picture="image-to-video" in endpoints,
                           reference_pictures="reference-to-video" in endpoints)
    rates, suggested = _price(display, kind) if display else (None, None)
    # Shortsmith's Sunra calls use the Gemini models' field names (providers/sunra.py).
    gemini = alias.startswith("google/gemini-")
    return row(alias, model.get("display_name") or model.get("name") or alias, maker,
               (model.get("owner") or {}).get("name") or maker, kind=kind,
               abilities=abilities, rates=rates, price_text=display, suggested=suggested,
               note=None if kind == "text" or gemini else NOTE)


def _price(display: str, kind: str) -> tuple[dict | None, float | None]:
    """(rates, suggested). A whole display that is one figure in a unit Shortsmith counts
    is a rate. Anything else, a range or a price per token, is confirmed, suggesting the
    highest figure priced in the confirm's own unit, or nothing (decision 12)."""
    text = display.strip()
    for unit in _RATE_UNITS[kind]:
        one = re.fullmatch(_priced_in(unit), text, re.IGNORECASE)
        if one and one[2] is None:  # one figure, not a range
            figure = float(one[1])
            if unit == "per_image":
                return {"per_image": figure}, None
            return {"per_second": figure / 60 if unit == "per_minute" else figure}, None
    priced = re.finditer(_priced_in(CONFIRM_UNITS[kind]), text, re.IGNORECASE)
    figures = [float(n) for match in priced for n in match.groups() if n]
    return None, max(figures) if figures else None
