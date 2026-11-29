"""Google's models: built in, priced from costs.PRICES, the one price store (decision 10)."""

from app import costs
from app.catalog.rows import row

_SEES_ALL = ("thinks", "reads_pictures", "watches_video")
# id: (kind, friendly name, abilities). Names follow docs/research.md.
MODELS = {
    "gemini-4-hydrogen": ("text", "Gemini 4 Hydrogen", _SEES_ALL),
    "gemini-4-argon": ("text", "Gemini 4 Argon", _SEES_ALL),
    "gemini-omni-1.2-flash": (
        "video",
        "Gemini Omni 1.2 Flash",
        ("vertical", "start_picture", "reference_pictures"),
    ),
    "gemini-nano-banana-2.1": ("image", "Nano Banana 2.1", ()),
    "gemini-3.1-flash-image": ("image", "Nano Banana 2", ()),
    "gemini-3.1-flash-lite-image": ("image", "Nano Banana 2 Lite", ()),
    "gemini-3-pro-image": ("image", "Nano Banana Pro", ()),
    "gemini-3.8-flash-tts": ("speech", "Gemini 3.8 Flash TTS", ()),
}


def rows(kind: str) -> list[dict]:
    # ponytail: hand-kept; Google has no list with prices and kinds to read instead.
    return [
        row(model_id, name, "google", "Google", kind=kind, abilities=abilities,
            rates=_rates(model_id))
        for model_id, (model_kind, name, abilities) in MODELS.items()
        if model_kind == kind
    ]


def _rates(model_id: str) -> dict:
    rates = costs.PRICES[model_id]
    if "video_output_per_1m" not in rates:
        return dict(rates)
    # A clip's price a second at each size, from its output token rate (720p ≈ $0.0695).
    per_token = rates["video_output_per_1m"] / 1_000_000
    return {
        "per_second_by_resolution": {
            resolution: tokens * per_token
            for resolution, tokens in costs.VIDEO_TOKENS_PER_SECOND.items()
        }
    }
