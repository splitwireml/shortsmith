"""OpenAI's models: a hand-kept table (research C2) and, with a key, OpenAI's own list,
which adds the ids the table lacks (decision 15). OpenAI has no price or kind API."""

import re
from datetime import UTC, datetime

import httpx

from app import costs
from app.catalog.rows import row
from app.config import Config
from app.providers import OPENAI_URL

_TEXT = ("thinks", "reads_pictures")
# id: (kind, friendly name, abilities). Rates come from costs.PRICES; an id not priced
# there yet is a row whose price the user confirms (decision 10).
TABLE = {
    "gpt-6.2-astra": ("text", "GPT-6.2 Astra", _TEXT),
    "gpt-6.2-sol": ("text", "GPT-6.2 Sol", _TEXT),
    "gpt-6.1-terra": ("text", "GPT-6.1 Terra", _TEXT),
    "gpt-6-luna": ("text", "GPT-6 Luna", _TEXT),
    "gpt-6-sol": ("text", "GPT-6 Sol", _TEXT),
    "gpt-6-astra": ("text", "GPT-6 Astra", _TEXT),
    "gpt-5.4-mini": ("text", "GPT-5.4 mini", _TEXT),
    "gpt-5-nano": ("text", "GPT-5 nano", _TEXT),
    "gpt-4o-mini": ("text", "GPT-4o mini", ("reads_pictures",)),
    "gpt-image-2.6-sunburst": ("image", "GPT Image 2.6 Sunburst", ()),
    "gpt-image-2.6-flare": ("image", "GPT Image 2.6 Flare", ()),
    "gpt-image-2.5-sunburst": ("image", "GPT Image 2.5 Sunburst", ()),
    "gpt-image-2.5-flare": ("image", "GPT Image 2.5 Flare", ()),
    "gpt-4o-mini-tts": ("speech", "GPT-4o mini TTS", ()),
}
# docs/15 "OpenAI speech": kept until it shuts down; revisit before then.
SHUTS_DOWN = {"gpt-4o-mini-tts": "2027-01-06"}
# Ids with these words are not wording models.
_NOT_TEXT = ("embedding", "whisper", "transcribe", "moderation", "realtime", "audio", "search")


def table(kind: str) -> list[dict]:
    """The table alone: there is no key, or OpenAI's list did not load."""
    return _rows(kind, {})


async def models(kind: str, config: Config, http: httpx.AsyncClient) -> list[dict]:
    # The key goes to OpenAI's own address only, whatever OPENAI_BASE_URL says.
    key = config.openai_api_key.get_secret_value()
    response = await http.get(f"{OPENAI_URL}/models", headers={"Authorization": f"Bearer {key}"})
    response.raise_for_status()
    return _rows(kind, {model["id"]: model for model in response.json()["data"]})


def _rows(kind: str, listed: dict[str, dict]) -> list[dict]:
    today = datetime.now(UTC).date().isoformat()
    ids = [model_id for model_id, (model_kind, *_) in TABLE.items() if model_kind == kind]
    ids += [model_id for model_id in listed if model_id not in TABLE and _kind(model_id) == kind]
    rows = []
    for model_id in ids:
        found = listed.get(model_id, {})
        shuts_down = found.get("shutdown_date") or SHUTS_DOWN.get(model_id)
        if shuts_down and shuts_down < today:
            continue  # shut down: hidden, table row or not
        _, name, abilities = TABLE.get(model_id, (kind, model_id, ()))
        rates = dict(costs.PRICES[model_id]) if model_id in costs.PRICES else None
        rows.append(row(model_id, name, "openai", "OpenAI", kind=kind,
                        created=found.get("created"), abilities=abilities, rates=rates,
                        shuts_down=shuts_down))
    return rows


def _kind(model_id: str) -> str | None:
    # ponytail: OpenAI's list gives no kinds, so the id's words decide; the rest are dropped.
    if "image" in model_id or "dall-e" in model_id:
        return "image"
    if "tts" in model_id:
        return "speech"
    if re.match(r"gpt-|chatgpt|o\d", model_id) and not any(w in model_id for w in _NOT_TEXT):
        return "text"
    return None
