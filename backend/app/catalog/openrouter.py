"""OpenRouter's public lists (docs/15 "Model lists", decisions 13 and 19 on; research §A).

Text has per-token prices. A clip's `pricing_skus` keys name their unit; only the plain
"a second" ones are read. Pictures and speech come from their own lists, with prices
joined from /models whose unit is unstated, so those rows ask for a price.
"""

import re
from decimal import Decimal

import httpx

from app.catalog.rows import having, row
from app.config import Config

BASE = "https://openrouter.ai/api/v1"
_LISTS = {"image": "/images/models", "speech": "/audio/speech/models"}
# The amounts of a picture or speech price that a call of Shortsmith's can be charged.
_MEDIA_PRICES = ("prompt", "completion", "image", "image_token", "image_output")
# Clip price keys read as a price a second, at a resolution or not. Any other key on a row
# makes the whole row a confirm, even beside known keys (decision 19).
_DOLLARS = re.compile(r"duration_seconds(?:_with_audio)?(?:_(\d+[pk]))?")
_CENTS = re.compile(r"cents_per_(?:video_output_)?second(?:_output)?(?:_(\d+[pk]))?")


async def models(kind: str, config: Config, http: httpx.AsyncClient) -> list[dict]:
    # The lists answer without a key today, but the docs ask for one, so send ours when we
    # have it. httpx already asks for gzip (the text list is 900 KB raw, 86 KB gzipped).
    key = config.openrouter_api_key.get_secret_value()
    headers = {"Authorization": f"Bearer {key}"} if key else {}

    async def get(path: str, **params: str) -> list[dict]:
        response = await http.get(BASE + path, params=params, headers=headers)
        response.raise_for_status()
        return response.json()["data"]

    if kind == "text":
        found = await get("/models", endpoints="/api/v1/chat/completions")
        return [
            _text(model) for model in found
            if not model["id"].endswith((":batch", ":free"))
            and model["architecture"]["output_modalities"] == ["text"]
        ]
    if kind == "video":
        return [_video(model) for model in await get("/videos/models")]
    priced = await get("/models", output_modalities=kind)
    prices = {model["id"]: model.get("pricing") or {} for model in priced}
    return [_unit_unclear(model, kind, prices.get(model["id"], {}))
            for model in await get(_LISTS[kind])]


def _text(model: dict) -> dict:
    # ponytail: the list's base price only; long-context `overrides` cost more, and
    # Shortsmith's prompts are short. An answer's own cost still wins in the ledger.
    pricing = model.get("pricing") or {}
    prompt, completion = _number(pricing.get("prompt")), _number(pricing.get("completion"))
    rates = None
    if prompt is not None and completion is not None:
        rates = {"input_per_1m": float(prompt * 1_000_000),
                 "output_per_1m": float(completion * 1_000_000)}
    inputs = model["architecture"].get("input_modalities") or []
    abilities = having(thinks="reasoning" in (model.get("supported_parameters") or []),
                       reads_pictures="image" in inputs, watches_video="video" in inputs)
    return row(model["id"], *_names(model), kind="text", created=model.get("created"),
               context=model.get("context_length"), abilities=abilities, rates=rates,
               shuts_down=model.get("expiration_date"))


def _video(model: dict) -> dict:
    # `reference_pictures` stays off: no field on OpenRouter says so (decision 13).
    skus = model.get("pricing_skus") or {}
    rates = _per_second(skus)
    abilities = having(vertical="9:16" in (model.get("supported_aspect_ratios") or []),
                       start_picture=bool(model.get("supported_frame_images")))
    # Without a figure to trust, the row shows OpenRouter's own keys to confirm from.
    listed = ", ".join(f"{key} {value}" for key, value in skus.items())
    return row(model["id"], *_names(model), kind="video", created=model.get("created"),
               abilities=abilities, rates=rates, price_text=None if rates else listed)


def _per_second(skus: dict) -> dict | None:
    """Dollars a second, per resolution when the key names one; None when any key is
    another kind of price, any price varies, or there is none. The highest price wins."""
    rates: dict = {}
    for key, raw in skus.items():
        dollars = _DOLLARS.fullmatch(key)
        match = dollars or _CENTS.fullmatch(key)
        value = _number(raw)
        if match is None or value is None:
            return None
        price = float(value if dollars else value / 100)
        if match[1] is None:
            rates["per_second"] = max(price, rates.get("per_second", 0.0))
        else:
            by_resolution = rates.setdefault("per_second_by_resolution", {})
            by_resolution[match[1]] = max(price, by_resolution.get(match[1], 0.0))
    return rates or None


def _unit_unclear(model: dict, kind: str, pricing: dict) -> dict:
    # ponytail: OpenRouter states no unit for picture and speech prices (per token or per
    # character, research A2), so they are shown as listed, and the user confirms a figure
    # per picture or per minute, with nothing suggested (decision 12).
    listed = [f"{field} ${pricing[field]}" for field in _MEDIA_PRICES
              if _number(pricing.get(field))]
    return row(model["id"], *_names(model), kind=kind, created=model.get("created"),
               price_text=", ".join(listed) + " (unit unclear)" if listed else "")


def _names(model: dict) -> tuple[str, str, str]:
    """(name, maker, maker_name): "Google: Gemini 4 Neon" is Google's Gemini 4 Neon. The
    maker is the id before "/", a leading "~" stripped (decision 13)."""
    maker = model["id"].lstrip("~").split("/")[0]
    label = model.get("name") or model["id"]
    maker_name, colon, name = label.partition(": ")
    return (name, maker, maker_name) if colon else (label, maker, maker)


def _number(raw: object) -> Decimal | None:
    """A price string as a number; None when it is not one, or is below 0: a router's -1
    means the price varies, so the user confirms one."""
    try:
        value = Decimal(str(raw))
        return value if value >= 0 else None
    except ArithmeticError:  # decimal.InvalidOperation: "abc", None, NaN
        return None
