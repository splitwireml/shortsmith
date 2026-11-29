"""M1: one price store, and which providers each slot takes (docs/15-model-picker.md,
"Providers and keys", "Prices: one store", "Tests" -> M1 and Manager decision 3).

No network. Choices where the doc is silent:
- `model_prices` merges per model id: a new entry for an id replaces that id's old entry.
- A refused PUT saves nothing, as every refused PUT does today.
"""

import pytest
from pytest import approx

from app import costs
from app.db import get_settings
from app.models import Stage, UnitKind

EVERY = ("google", "openrouter", "sunra", "openai", "openai_compatible")
ALLOWED = {  # the plan's table
    "video": ("google", "openrouter", "sunra"),
    "image": EVERY, "voice": EVERY,
    "planner": EVERY, "analyst": EVERY, "helper": EVERY,
    "reviewer": ("google", "openrouter"),  # it watches the video
}
GOOGLE_IDS = {"video": "gemini-omni-1.2-flash", "image": "gemini-nano-banana-2.1",
              "voice": "gemini-3.8-flash-tts"}  # any other slot: gemini-4-hydrogen
SONNET = "anthropic/claude-sonnet-5-5"  # a Sunra text model; Sunra publishes no text prices
CLIP = "kling/kling-v3-pro"  # a clip model from a list, priced by resolution
OPENAI_TEXT = ("gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna", "gpt-6-sol",
               "gpt-6-astra", "gpt-5.4-mini", "gpt-5-nano", "gpt-4o-mini")  # research C2
OPENAI_PICTURES = ("gpt-image-2.6-flare", "gpt-image-2.5-sunburst", "gpt-image-2.5-flare")


def entry(source: str = "list", **rates) -> dict:
    return {"rates": rates, "name": "A model", "price_text": "", "source": source}


def model_for(slot: str, provider: str) -> str:
    if provider == "google":
        return GOOGLE_IDS.get(slot, "gemini-4-hydrogen")
    if provider in ("openrouter", "sunra"):
        return f"acme/{slot}-model"  # maker first, as their lists name them
    return f"acme-{slot}-model"  # priced in the same PUT


@pytest.mark.parametrize("slot", ALLOWED)
def test_each_slot_takes_only_its_providers(client, slot):
    for provider in EVERY:
        model = model_for(slot, provider)
        price = entry(input_per_1m=1.0, output_per_1m=2.0, per_image=0.04, per_second=0.1)
        answer = client.put("/api/settings", json={
            f"{slot}_provider": provider, f"{slot}_model": model, "model_prices": {model: price}})
        expected = 200 if provider in ALLOWED[slot] else 422
        assert answer.status_code == expected, (slot, provider, answer.text)


def test_model_prices_merge_and_refuse_unknown_keys_and_negative_rates(client):
    def put(prices: dict):
        return client.put("/api/settings", json={"model_prices": prices})

    def store() -> dict:
        return client.get("/api/settings").json()["model_prices"]

    assert store() == {}
    sonnet = entry("you", input_per_1m=3.0, output_per_1m=15.0)
    clip = entry(per_second_by_resolution={"720p": 0.0695, "1080p": 0.1})
    assert put({SONNET: sonnet}).status_code == 200
    assert put({CLIP: clip}).status_code == 200
    assert store() == {SONNET: sonnet, CLIP: clip}  # merged in, never the whole dict replaced
    cheaper = entry("you", input_per_1m=2.5, output_per_1m=12.0)
    assert put({SONNET: cheaper}).status_code == 200
    assert store() == {SONNET: cheaper, CLIP: clip}

    for bad in (entry(),  # no rates at all: nothing to price with (Manager decision 18)
                entry(per_token=0.001),  # not a rate Shortsmith knows
                entry(input_per_1m=-0.01, output_per_1m=1.0),
                entry(per_second_by_resolution={"720p": 0.07, "1080p": -0.1}),
                {**entry(per_image=0.04), "source": "guess"}):
        refused = put({"acme/new-model": bad, SONNET: sonnet})
        assert refused.status_code == 422, (bad, refused.text)
    assert store() == {SONNET: cheaper, CLIP: clip}  # nothing saved, not even the good entry


def test_a_model_needs_a_price_from_the_table_or_the_store(client):
    def put(**fields):
        return client.put("/api/settings", json=fields)

    for unpriced in ({"planner_provider": "sunra", "planner_model": SONNET},
                     {"video_provider": "sunra", "video_model": CLIP},
                     {"helper_provider": "openai_compatible", "helper_model": "llama3.3"},
                     {"video_provider": "openrouter", "video_model": "acme/new-clips"}):
        refused = put(**unpriced)
        assert refused.status_code == 422, unpriced
        assert "list" in refused.json()["detail"], refused.text  # pick the model from the list

    in_this_put = put(planner_provider="sunra", planner_model=SONNET,
                      model_prices={SONNET: entry("you", input_per_1m=3.0, output_per_1m=15.0)})
    assert in_this_put.status_code == 200, in_this_put.text
    assert put(model_prices={CLIP: entry(per_second=0.42)}).status_code == 200
    saved_before = put(video_provider="sunra", video_model=CLIP)
    assert saved_before.status_code == 200, saved_before.text

    for model in OPENAI_TEXT:  # OpenAI's own table: nothing to confirm
        assert put(analyst_provider="openai", analyst_model=model).status_code == 200, model
    for model in OPENAI_PICTURES:
        assert put(image_provider="openai", image_model=model).status_code == 200, model
    # O1's exception stands: an OpenRouter wording step is billed what its answer says.
    assert put(helper_provider="openrouter", helper_model="acme/brand-new").status_code == 200


def test_a_price_must_fit_what_its_slot_makes(client):
    def put(**fields):
        return client.put("/api/settings", json=fields)

    refused = put(image_provider="openai", image_model="gpt-6.2-sol")  # text rates, no picture
    assert refused.status_code == 422 and "list" in refused.json()["detail"], refused.text
    assert put(video_provider="sunra", video_model=CLIP,
               model_prices={CLIP: entry(per_second=0.42)}).status_code == 200
    # Re-pricing the clip model in use with token rates leaves clips unpriceable.
    assert put(model_prices={CLIP: entry(input_per_1m=1.0, output_per_1m=2.0)}).status_code == 422
    assert client.get("/api/settings").json()["model_prices"][CLIP] == entry(per_second=0.42)


def test_the_store_prices_estimates_and_the_ledger_after_the_table(session):
    settings = get_settings(session)
    settings.model_prices = {
        CLIP: entry(per_second_by_resolution={"720p": 0.07, "1080p": 0.12}),
        "acme/clips": entry(per_second=0.05, per_second_by_resolution={"720p": 0.03}),
        "acme/voice": entry(per_second=0.002),
        "acme/pictures": entry(per_image=0.03),
        "gemini-omni-1.2-flash": entry(per_second=0.0001),  # the table is hand-checked: it wins
    }
    session.add(settings)
    session.commit()

    def clip_usd(model: str, seconds: float, resolution: str) -> float:
        settings.video_model = model
        return costs.estimate_video_usd(settings, seconds, resolution)

    assert clip_usd(CLIP, 5, "720p") == approx(0.35)
    assert clip_usd(CLIP, 5, "4k") == approx(0.60)  # not listed, no per_second: the highest rate
    assert clip_usd("acme/clips", 5, "720p") == approx(0.15)
    assert clip_usd("acme/clips", 5, "1080p") == approx(0.25)  # not listed: per_second
    assert clip_usd("gemini-omni-1.2-flash", 1, "720p") == approx(5792 * 12.00 / 1_000_000)
    settings.image_model = "acme/pictures"
    assert costs.estimate_image_usd(settings) == approx(0.03)
    sunburst = costs.PRICES["gpt-image-2.6-sunburst"]["per_image"]
    for model in OPENAI_PICTURES:  # priced per picture like 2.6 sunburst
        settings.image_model = model
        assert costs.estimate_image_usd(settings) == approx(sunburst), model

    def ledger(model: str, units: float, kind: UnitKind, **extra) -> float:
        return costs.record(session, stage=Stage.video, model=model, reason="Made it", units=units,
                            unit_kind=kind, **extra).cost_usd

    assert ledger(CLIP, 4, UnitKind.video_seconds, resolution="1080p") == approx(0.48)
    assert ledger("acme/voice", 3, UnitKind.audio_seconds) == approx(0.006)
    assert ledger("acme/pictures", 1, UnitKind.images) == approx(0.03)
    # An answer's own cost (OpenRouter, Sunra's units) still wins.
    assert ledger(CLIP, 4, UnitKind.video_seconds, resolution="1080p", cost_usd=0.5) == 0.5
