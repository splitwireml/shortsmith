"""M3: `chosen` on GET and PUT /settings, what the closed picker rows show
(docs/15-model-picker.md, "Prices: one store" and Manager decisions 2, 29 and 36).

Each entry is {name, price_text, rates}, and the price is the one the ledger uses
(decision 36): a model in costs.PRICES shows PRICES' price (in the built-in row's
form where there is one), whatever entry the same id has; any other model shows
its entry's rates and text. The name comes from the entry, the built-in row
(the slot's provider and kind), else the id.

No network. Names and words are read from the built-in rows and rows.words themselves
(decision 11 pins only Sunra's wording), so this checks where each part comes from.
"""

from pytest import approx

from app import costs
from app.catalog import google, openai
from app.catalog.rows import words

SLOTS = ("video", "image", "voice", "planner", "reviewer", "analyst", "helper")
KIND = {"video": "video", "image": "image", "voice": "speech"}  # the wording steps: text


def built_in(provider: str, slot: str, model: str) -> dict:
    """What `chosen` shows for a model with no model_prices entry and a built-in row."""
    rows = (google.rows if provider == "google" else openai.table)(KIND.get(slot, "text"))
    found = next(r for r in rows if r["id"] == model)
    return {"name": found["name"], "price_text": found["price_text"], "rates": found["rates"]}


def test_get_names_and_prices_every_slot_from_google_by_default(client):
    settings = client.get("/api/settings").json()
    assert set(settings["chosen"]) == set(SLOTS)
    for slot in SLOTS:
        expected = built_in("google", slot, settings[f"{slot}_model"])
        assert settings["chosen"][slot] == expected, slot
        assert settings["chosen"][slot]["rates"], slot  # every built-in row is priced
    planner = settings["chosen"]["planner"]
    assert planner["name"] == "Gemini 4 Hydrogen"  # the friendly name, not the id
    assert planner["rates"] == costs.PRICES["gemini-4-hydrogen"]
    assert planner["price_text"]
    # Clips are priced a second at each size, as Google's built-in row has them, not in
    # the video tokens the hand-checked table uses.
    clips = settings["chosen"]["video"]
    assert list(clips["rates"]) == ["per_second_by_resolution"]
    assert clips["rates"]["per_second_by_resolution"]["720p"] == approx(0.0695, abs=0.0001)
    assert "per second" in clips["price_text"]


def test_put_answers_with_chosen_from_openai_built_in_table(client):
    saved = client.put("/api/settings", json={
        "planner_provider": "openai", "planner_model": "gpt-6.2-sol",
        "image_provider": "openai", "image_model": "gpt-image-2.6-sunburst",
    })
    assert saved.status_code == 200, saved.text
    chosen = saved.json()["chosen"]
    assert chosen["planner"] == built_in("openai", "planner", "gpt-6.2-sol")
    assert chosen["image"] == built_in("openai", "image", "gpt-image-2.6-sunburst")
    assert chosen["planner"]["name"] == "GPT-6.2 Sol"
    assert client.get("/api/settings").json()["chosen"] == chosen


def test_a_model_prices_pick_keeps_its_own_name_and_price_text(client):
    picture = {"rates": {"per_image": 0.3}, "name": "Acme Pic",
               "price_text": "$0.30 per request (up to 4 images)", "source": "list"}
    clip = {"rates": {"per_second": 0.42}, "name": "Acme Clip", "price_text": "", "source": "you"}
    mine = {"rates": {"input_per_1m": 1.0, "output_per_1m": 5.0}, "name": "My Hydrogen",
            "price_text": "$1.00 · $5.00 in · out, per 1M tokens", "source": "you"}
    saved = client.put("/api/settings", json={
        "image_provider": "sunra", "image_model": "acme/pic",
        "video_provider": "sunra", "video_model": "acme/clip",
        "model_prices": {"acme/pic": picture, "acme/clip": clip, "gemini-4-hydrogen": mine},
    })
    assert saved.status_code == 200, saved.text
    chosen = saved.json()["chosen"]
    assert chosen["image"] == {"name": "Acme Pic", "price_text": "$0.30 per request (up to 4 images)",
                               "rates": {"per_image": 0.3}}
    # An entry with no price text gets the server's wording of its rates.
    assert chosen["video"] == {"name": "Acme Clip", "price_text": words({"per_second": 0.42}),
                               "rates": {"per_second": 0.42}}
    # The name is the entry's, but gemini-4-hydrogen is in PRICES, so the price
    # shown is the hand-checked one the ledger uses, not the entry's (decision 36).
    for slot in ("planner", "analyst", "helper"):  # all gemini-4-hydrogen by default
        assert chosen[slot] == {"name": "My Hydrogen",
                                "price_text": built_in("google", slot, "gemini-4-hydrogen")["price_text"],
                                "rates": costs.PRICES["gemini-4-hydrogen"]}, slot
    assert chosen["reviewer"] == built_in("google", "reviewer", "gemini-4-argon")  # untouched


def test_a_prices_id_confirmed_at_zero_still_shows_the_table_price(client):
    # Review finding 1: an exact id on your own server that happens to be a
    # hand-checked model, confirmed free, is billed from PRICES — so the
    # closed row must not say "Free" (decision 36).
    free = {"rates": {"input_per_1m": 0.0, "output_per_1m": 0.0}, "name": "My Mini",
            "price_text": "Free", "source": "you"}
    saved = client.put("/api/settings", json={
        "planner_provider": "openai_compatible", "planner_model": "gpt-4o-mini",
        "model_prices": {"gpt-4o-mini": free},
    })
    assert saved.status_code == 200, saved.text
    rates = costs.PRICES["gpt-4o-mini"]
    assert saved.json()["chosen"]["planner"] == {"name": "My Mini",
                                                  "price_text": words(rates), "rates": rates}


def test_an_unknown_id_shows_itself_with_no_price(client):
    # An OpenRouter wording step needs no price (its answers carry their cost), and
    # OpenRouter has no built-in rows, so there is nothing to name or price it from.
    saved = client.put("/api/settings", json={
        "helper_provider": "openrouter", "helper_model": "acme/thinker-2"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["chosen"]["helper"] == {"name": "acme/thinker-2", "price_text": "",
                                                "rates": None}


def test_an_openrouter_twin_is_priced_from_the_table_but_named_by_its_id(client):
    # google/gemini-4-hydrogen is in PRICES (priced as its Google twin), but it is not a
    # row of Google's built-in list, and OpenRouter has none.
    saved = client.put("/api/settings", json={
        "analyst_provider": "openrouter", "analyst_model": "google/gemini-4-hydrogen"})
    assert saved.status_code == 200, saved.text
    rates = costs.PRICES["google/gemini-4-hydrogen"]
    assert saved.json()["chosen"]["analyst"] == {"name": "google/gemini-4-hydrogen",
                                                 "price_text": words(rates), "rates": rates}


def test_chosen_is_read_only(client):
    # The page sends the whole row back on save; a `chosen` in it changes nothing.
    current = client.get("/api/settings").json()
    forged = {slot: {"name": "Forged", "price_text": "$0", "rates": {"per_image": 0}}
              for slot in SLOTS}
    saved = client.put("/api/settings", json={**current, "chosen": forged})
    assert saved.status_code == 200, saved.text
    assert saved.json()["chosen"] == current["chosen"]
    assert client.get("/api/settings").json()["chosen"] == current["chosen"]
