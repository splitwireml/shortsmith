"""M2: each provider's model list through GET /api/models (docs/15-model-picker.md, "Model
lists" and Manager decisions 6-16).

Every catalogue GET is answered from the canned files in tests/catalog (decision 6), never
the internet. Practice mode is on, as in a fresh app: lists are free GETs and work in it.
"""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pytest import approx

from app.costs import PRICES, VIDEO_TOKENS_PER_SECOND
from app.main import create_app
from conftest import make_config

CANNED = Path(__file__).parent / "catalog"
OPENAI_KEY = "sk-openai-test-key-must-stay-at-openai"
OPENROUTER_KEY = "or-test-key-for-the-list"
OWN_BASE = "http://ai-box.lan:8000/v1"
OWN_KEY = "own-server-test-key"
NO_KEY_PROBLEM = "Add your OpenAI key to see every model."
NO_ADDRESS_PROBLEM = "Add your server's address under API keys."

ROW_KEYS = {"id", "name", "maker", "maker_name", "created", "context", "abilities", "price_text",
            "rates", "confirm", "shuts_down", "note"}
RATE_KEYS = {"input_per_1m", "output_per_1m", "per_image", "audio_output_per_1m", "per_second",
             "per_second_by_resolution"}
UNITS = {"per_1m_tokens", "per_image", "per_second", "per_minute"}
OPENROUTER_LISTS = {"/api/v1/videos/models": "openrouter_videos_models.json",
                    "/api/v1/images/models": "openrouter_images_models.json",
                    "/api/v1/audio/speech/models": "openrouter_audio_speech_models.json"}


def canned(name: str) -> dict:
    return json.loads((CANNED / name).read_text())


def catalogues(request: httpx.Request) -> httpx.Response:
    """The providers' list endpoints, answering the way the real ones do."""
    url, query = request.url, request.url.params
    if (url.host, url.path) == ("openrouter.ai", "/api/v1/models"):
        kind = query.get("output_modalities", "text")
        if kind != "text":  # the picture and speech price lists
            name = f"openrouter_models_{kind}.json"
            return httpx.Response(200, json=canned(name)) if (CANNED / name).exists() else missing(url)
        return httpx.Response(200, json=canned("openrouter_models.json"))  # the query is asserted
    if url.host == "openrouter.ai" and url.path in OPENROUTER_LISTS:
        return httpx.Response(200, json=canned(OPENROUTER_LISTS[url.path]))
    if (url.host, url.path) == ("api.sunra.ai", "/v1/models"):
        body = canned("sunra_models.json")
        body["data"] = body["data"][: int(query.get("limit", 10))]  # Sunra's default page is 10
        return httpx.Response(200, json=body)
    if url.host == "api.sunra.ai" and url.path.startswith("/v1/pricing/model/"):
        card = url.path.removeprefix("/v1/pricing/model/").replace("/endpoint/", "/")
        cards = canned("sunra_price_cards.json")
        return httpx.Response(200, json=cards[card]) if card in cards else missing(url)
    if (url.host, url.path) == ("api.openai.com", "/v1/models"):
        if request.headers.get("authorization") != f"Bearer {OPENAI_KEY}":
            return httpx.Response(401, json={"error": {"message": "Missing bearer authentication"}})
        return httpx.Response(200, json=canned("openai_models.json"))
    if (url.host, url.path) == ("ai-box.lan", "/v1/models"):
        return httpx.Response(200, json=canned("own_server_models.json"))
    return missing(url)


def missing(url: httpx.URL) -> httpx.Response:
    return httpx.Response(404, json={"error": f"Cannot GET {url.path}"})


@pytest.fixture
def network(monkeypatch):
    """Decision 6: the transport under every httpx.AsyncClient answers from tests/catalog."""
    net = SimpleNamespace(sent=[], answer=catalogues)

    async def handle(self, request):
        net.sent.append(request)
        return net.answer(request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return net


def get_list(client, provider: str, kind: str, **params) -> dict:
    """GET /api/models, checking the shape every answer and row shares."""
    r = client.get("/api/models", params={"provider": provider, "kind": kind, **params})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"models", "fetched_at", "source", "problem"}
    for row in body["models"]:
        assert set(row) == ROW_KEYS, row
        assert isinstance(row["price_text"], str), row
        assert isinstance(row["abilities"], list), row  # the names of the abilities that apply
        if row["rates"] is None:  # the user must confirm a price
            assert set(row["confirm"]) == {"unit", "suggested"}, row
            assert row["confirm"]["unit"] in UNITS, row
        else:  # only keys PUT /settings accepts in model_prices
            assert row["confirm"] is None and set(row["rates"]) <= RATE_KEYS, row
    return body


def by_id(body: dict) -> dict[str, dict]:
    return {row["id"]: row for row in body["models"]}


def abilities(row: dict) -> set[str]:
    return set(row["abilities"])


def on_day(monkeypatch, day: str) -> None:
    """The OpenAI list's clock reads `day`, so a real shutdown date cannot age a test."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(day).replace(tzinfo=tz)

    monkeypatch.setattr("app.catalog.openai.datetime", Clock)


def test_openrouter_text_keeps_chat_models_with_their_prices(client, config, network):
    body = get_list(client, "openrouter", "text")
    assert (body["source"], body["problem"]) == ("live", None) and body["fetched_at"]
    rows = by_id(body)
    # The :batch and :free clones and the picture model are gone.
    assert set(rows) == {"google/gemini-4-neon", "openai/gpt-6.2-sol", "anthropic/claude-haiku-5.5",
                         "~deepseek/deepseek-pro-latest", "mistralai/pixtral-large-2502",
                         "rekaai/reka-flash-3", "openrouter/fusion"}
    router = rows["openrouter/fusion"]  # priced -1: a router's price varies, so it is confirmed
    assert (router["rates"], router["confirm"]) == (None, {"unit": "per_1m_tokens", "suggested": None})
    neon = rows["google/gemini-4-neon"]
    assert (neon["maker"], neon["maker_name"], neon["name"]) == ("google", "Google", "Gemini 4 Neon")
    assert neon["rates"] == approx({"input_per_1m": 3.0, "output_per_1m": 15.0})
    assert (neon["created"], neon["context"]) == (1795006977, 1048576)
    assert {"thinks", "reads_pictures", "watches_video"} <= abilities(neon)
    alias = rows["~deepseek/deepseek-pro-latest"]
    assert (alias["maker"], alias["maker_name"], alias["name"]) == (
        "deepseek", "DeepSeek", "DeepSeek Pro Latest")
    assert alias["rates"] == approx({"input_per_1m": 0.0999, "output_per_1m": 5.0})
    assert abilities(alias).isdisjoint({"reads_pictures", "watches_video"})
    assert "watches_video" not in abilities(rows["openai/gpt-6.2-sol"])
    assert "thinks" not in abilities(rows["mistralai/pixtral-large-2502"])
    reka = rows["rekaai/reka-flash-3"]  # a name with no "Maker: " part
    assert (reka["maker"], reka["name"]) == ("rekaai", "Reka Flash 3")
    [sent] = network.sent
    assert sent.url.params["endpoints"] == "/api/v1/chat/completions"  # OpenRouter keeps chat ones
    assert "authorization" not in sent.headers  # public list, and no key yet
    assert "gzip" in sent.headers["accept-encoding"]

    config.openrouter_api_key = SecretStr(OPENROUTER_KEY)  # saved under API keys
    get_list(client, "openrouter", "text", refresh=1)
    assert network.sent[-1].headers["authorization"] == f"Bearer {OPENROUTER_KEY}"


def test_openrouter_video_prices_per_second_by_resolution(client, network):
    rows = by_id(get_list(client, "openrouter", "video"))
    omni = rows["google/gemini-omni-1.2-flash"]  # duration_seconds_with_audio[_<res>]
    assert (omni["maker"], omni["maker_name"], omni["name"]) == (
        "google", "Google", "Gemini Omni 1.2 Flash")
    assert omni["rates"]["per_second"] == approx(0.104256)  # the key without a resolution
    assert omni["rates"]["per_second_by_resolution"] == approx(
        {"360p": 0.023172, "720p": 0.069504, "4k": 0.208512})
    assert {"vertical", "start_picture"} <= abilities(omni)
    assert rows["alibaba/wan-3.0"]["rates"]["per_second_by_resolution"] == approx(
        {"480p": 0.05, "720p": 0.1, "1080p": 0.2})
    cents = rows["tbc/mischief-1"]  # cents_per_video_output_second_<res>, in cents
    assert cents["rates"]["per_second_by_resolution"] == approx({"480p": 0.005, "720p": 0.01})
    assert "vertical" not in abilities(cents) and "start_picture" in abilities(cents)
    assert rows["runway/gen-4.5"]["rates"]["per_second"] == approx(0.12)  # cents_per_second_output
    avatar = rows["heygen/avatar-iv"]  # duration_seconds; takes no frame pictures
    assert avatar["rates"]["per_second"] == approx(0.05)
    assert "start_picture" not in abilities(avatar)
    tokens = rows["bytedance/seedance-2.5-flash"]  # video_tokens: no per-second figure
    assert tokens["rates"] is None
    assert tokens["confirm"] == {"unit": "per_second", "suggested": None}
    # Decision 19: one unknown key (cents_per_image_input) makes the whole row a confirm,
    # though its cents_per_video_output_second_<res> keys are known.
    mixed = rows["x-ai/grok-imagine-video-1.5"]
    assert mixed["rates"] is None and mixed["confirm"]["unit"] == "per_second"
    assert not any("reference_pictures" in abilities(row) for row in rows.values())


def test_openrouter_pictures_and_speech_ask_for_a_price(client, network):
    # Their list prices are per token, not in the confirm's unit (decision 12).
    pictures = by_id(get_list(client, "openrouter", "image"))
    for model in ("openai/gpt-image-2.6-sunburst", "microsoft/mai-image-2.7-flash"):
        assert pictures[model]["confirm"] == {"unit": "per_image", "suggested": None}
    speech = by_id(get_list(client, "openrouter", "speech"))
    for model in ("elevenlabs/eleven-v4", "qwen/qwen3-tts-1.7b"):
        assert speech[model]["confirm"] == {"unit": "per_minute", "suggested": None}
    assert speech["elevenlabs/eleven-v4"]["name"] == "Eleven v4"
    # As OpenRouter lists it: per token or per character is not known (research A2).
    assert speech["qwen/qwen3-tts-1.7b"]["price_text"] == "prompt $0.00002 (unit unclear)"


def test_sunra_kinds_come_from_endpoint_names(client, network):
    kinds = {kind: by_id(get_list(client, "sunra", kind)) for kind in ("video", "image", "speech", "text")}
    # Endpoints outside the plan's lists (video-upscale, image, speech-to-text) count for nothing.
    assert set(kinds["video"]) == {"kling/kling-v3-4k", "kling/kling-v4",
                                   "google/gemini-omni-1.2-flash", "bytedance/seedance-2.5"}
    assert set(kinds["image"]) == {"bytedance/seedream-5.5", "ideogram/ideogram-v4.6",
                                   "google/gemini-nano-banana-2.1"}
    assert set(kinds["speech"]) == {"elevenlabs/eleven-v4", "fish-audio/drama-3"}
    # Models marked is_llm with a chat endpoint; the embeddings-only one is left out.
    assert set(kinds["text"]) == {"google/gemini-4-neon", "anthropic/claude-sonnet-5-5",
                                  "openai/gpt-6.2-sol"}
    kling = kinds["video"]["kling/kling-v3-4k"]
    assert (kling["maker"], kling["maker_name"]) == ("kling", "kling")
    for row in kinds["text"].values():  # Sunra publishes no text-model prices
        assert row["confirm"] == {"unit": "per_1m_tokens", "suggested": None}


def test_sunra_prices_come_from_its_price_cards(client, network):
    body = get_list(client, "sunra", "video")
    assert body["problem"] is None  # a missing card is not a problem
    rows = by_id(body)
    single = rows["kling/kling-v3-4k"]
    assert (single["rates"], single["price_text"]) == ({"per_second": approx(0.42)}, "$0.42/sec")
    ranged = rows["kling/kling-v4"]
    assert ranged["price_text"] == "$0.157-$0.627/sec"
    assert ranged["confirm"] == {"unit": "per_second", "suggested": approx(0.627)}  # the highest
    tokens = rows["bytedance/seedance-2.5"]
    assert tokens["price_text"] == "$2.90-$11.70 per M tokens"
    assert tokens["confirm"] == {"unit": "per_second", "suggested": None}  # not per second
    no_card = rows["google/gemini-omni-1.2-flash"]
    assert no_card["rates"] is None and no_card["confirm"]["unit"] == "per_second"
    assert single["note"] and ranged["note"]  # may want fields Shortsmith does not send
    assert no_card["note"] is None  # Gemini takes the usual ones
    # A figure counts only beside its own unit: "images" further on suggests nothing.
    per_request = by_id(get_list(client, "sunra", "image"))["bytedance/seedream-5.5"]
    assert per_request["price_text"] == "$0.30 per request (up to 4 images)"
    assert per_request["confirm"] == {"unit": "per_image", "suggested": None}


def test_openai_without_a_key_shows_the_built_in_table(client, network, monkeypatch):
    on_day(monkeypatch, "2026-12-01")  # before gpt-4o-mini-tts shuts down
    lists = {kind: get_list(client, "openai", kind) for kind in ("text", "image", "speech")}
    for body in lists.values():
        assert (body["source"], body["fetched_at"], body["problem"]) == (
            "built_in", None, NO_KEY_PROBLEM)
    assert network.sent == []
    rows = {kind: by_id(body) for kind, body in lists.items()}
    assert {"gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna", "gpt-6-sol",
            "gpt-6-astra", "gpt-5.4-mini", "gpt-5-nano", "gpt-4o-mini"} <= set(rows["text"])
    assert {"gpt-image-2.6-sunburst", "gpt-image-2.6-flare", "gpt-image-2.5-sunburst",
            "gpt-image-2.5-flare"} <= set(rows["image"])
    assert rows["speech"]["gpt-4o-mini-tts"]["shuts_down"] == "2027-01-06"
    assert not any("watches_video" in abilities(row) for row in rows["text"].values())
    for table in rows.values():
        for model, row in table.items():
            if model in PRICES:  # the one price store (decision 10)
                assert row["rates"] == approx(PRICES[model]), model
            else:  # a confirm row until M1 prices it
                assert row["rates"] is None, model
    on_day(monkeypatch, "2027-01-07")  # after it: hidden, table row or not
    assert "gpt-4o-mini-tts" not in by_id(get_list(client, "openai", "speech"))


def test_openai_with_a_key_adds_its_own_list(tmp_path, network):
    # A custom OPENAI_BASE_URL no longer steers OpenAI: the key goes to OpenAI only.
    config = make_config(tmp_path, openai_api_key=OPENAI_KEY, openai_base_url=OWN_BASE)
    with TestClient(create_app(config)) as client:
        lists = {kind: get_list(client, "openai", kind) for kind in ("text", "image", "speech")}
    assert {(r.url.host, r.url.path) for r in network.sent} == {("api.openai.com", "/v1/models")}
    assert {r.headers["authorization"] for r in network.sent} == {f"Bearer {OPENAI_KEY}"}
    for body in lists.values():
        assert (body["source"], body["problem"]) == ("live", None)
    text, image, speech = (by_id(lists[kind]) for kind in ("text", "image", "speech"))
    assert {"gpt-6.2-sol", "gpt-6.2-sol-2026-11-01", "o5-mini", "chatgpt-4o-latest"} <= set(text)
    assert "gpt-6-sol" not in text  # shut down in 2001: hidden, table row or not
    assert {"gpt-image-2.6-sunburst", "gpt-image-1.5", "dall-e-3"} <= set(image)
    assert "tts-1-hd" in speech
    dropped = {"gpt-4o-transcribe", "gpt-realtime-2.1-mini", "gpt-audio-1.5",
               "gpt-4o-search-preview", "text-embedding-3-large", "whisper-1",
               "omni-moderation-latest", "davinci-002"}
    assert dropped.isdisjoint(set(text) | set(image) | set(speech))
    snapshot = text["gpt-6.2-sol-2026-11-01"]  # not in the table
    assert snapshot["confirm"] == {"unit": "per_1m_tokens", "suggested": None}
    assert snapshot["shuts_down"] == "2099-12-31"
    assert image["dall-e-3"]["confirm"] == {"unit": "per_image", "suggested": None}
    assert speech["tts-1-hd"]["shuts_down"] == "2099-01-06"


def test_your_own_server_lists_every_id_at_a_price_of_0(tmp_path, network):
    config = make_config(tmp_path, openai_api_key=OPENAI_KEY, openai_compatible_base_url=OWN_BASE,
                         openai_compatible_api_key=OWN_KEY)
    with TestClient(create_app(config)) as client:
        lists = {kind: by_id(get_list(client, "openai_compatible", kind))
                 for kind in ("text", "image", "speech")}
    for kind, rows in lists.items():
        assert set(rows) == {"llama3.3:70b", "qwen/qwen3-32b", "kokoro-tts"}, kind
        assert all(row["rates"] is None and row["confirm"]["suggested"] == 0
                   for row in rows.values()), kind
    assert lists["text"]["llama3.3:70b"]["confirm"]["unit"] == "per_1m_tokens"
    assert lists["image"]["llama3.3:70b"]["confirm"]["unit"] == "per_image"
    assert lists["text"]["qwen/qwen3-32b"]["maker"] == "qwen"
    assert lists["text"]["llama3.3:70b"]["maker"] == "library"  # owned_by when no "/"
    assert {str(r.url) for r in network.sent} == {f"{OWN_BASE}/models"}
    assert {r.headers.get("authorization") for r in network.sent} == {f"Bearer {OWN_KEY}"}


def test_your_own_server_never_gets_the_openai_key(tmp_path, network):
    config = make_config(tmp_path, openai_api_key=OPENAI_KEY, openai_compatible_base_url=OWN_BASE)
    with TestClient(create_app(config)) as client:
        assert get_list(client, "openai_compatible", "text")["models"]
    [sent] = network.sent
    assert "authorization" not in sent.headers  # it has no key of its own; many need none
    assert all(OPENAI_KEY not in value for value in sent.headers.values())

    # Passed explicitly so a developer's shell OPENAI_BASE_URL cannot become an address.
    no_address = make_config(tmp_path / "no-address", openai_api_key=OPENAI_KEY,
                             openai_base_url="https://api.openai.com/v1")
    with TestClient(create_app(no_address)) as client:
        body = get_list(client, "openai_compatible", "text")
    assert (body["models"], body["source"], body["problem"]) == ([], "built_in", NO_ADDRESS_PROBLEM)
    assert len(network.sent) == 1


def test_lists_are_cached_until_refreshed(client, network):
    first = get_list(client, "openrouter", "text")
    calls = len(network.sent)
    again = get_list(client, "openrouter", "text")
    assert (again["source"], again["fetched_at"], again["models"]) == (
        "cache", first["fetched_at"], first["models"])
    assert len(network.sent) == calls
    fresh = get_list(client, "openrouter", "text", refresh=1)
    assert fresh["source"] == "live" and len(network.sent) > calls
    network.answer = server_error  # a refresh that fails is a problem, and keeps what was kept
    failed = get_list(client, "openrouter", "text", refresh=1)
    assert (failed["source"], failed["models"]) == ("built_in", []) and failed["problem"]
    kept = get_list(client, "openrouter", "text")
    assert (kept["source"], kept["fetched_at"], kept["models"]) == (
        "cache", fresh["fetched_at"], fresh["models"])


def test_a_list_with_a_problem_is_not_cached(client, config, network):
    assert get_list(client, "openai", "text")["problem"] == NO_KEY_PROBLEM
    config.openai_api_key = SecretStr(OPENAI_KEY)  # saved under API keys
    body = get_list(client, "openai", "text")
    assert (body["source"], body["problem"]) == ("live", None)
    assert "o5-mini" in by_id(body)  # the whole list at once


def refused(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Connection refused", request=request)


def server_error(request: httpx.Request) -> httpx.Response:
    return httpx.Response(502, text="Bad gateway")


def not_json(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text="<html>Just a moment...</html>",
                          headers={"content-type": "text/html"})


@pytest.mark.parametrize("failure", [refused, server_error, not_json])
def test_a_failed_fetch_is_a_problem_never_a_500(tmp_path, network, failure):
    network.answer = failure
    config = make_config(tmp_path, openai_api_key=OPENAI_KEY, openai_compatible_base_url=OWN_BASE)
    with TestClient(create_app(config)) as client:
        lists = {provider: get_list(client, provider, "text")
                 for provider in ("openrouter", "sunra", "openai", "openai_compatible")}
    for provider, body in lists.items():
        assert (body["source"], body["fetched_at"]) == ("built_in", None), provider
        assert isinstance(body["problem"], str) and body["problem"], provider
    assert [lists[p]["models"] for p in ("openrouter", "sunra", "openai_compatible")] == [[], [], []]
    assert "gpt-6.2-sol" in by_id(lists["openai"])  # OpenAI's table still shows


def test_a_key_never_reaches_the_log(tmp_path, network, caplog):
    # Pasted with a curly quote, the key cannot go in a header, and httpx's error holds the
    # whole header. The assertion never prints the key itself.
    key = "sk-pasted-from-a-doc’-must-stay-out-of-the-log"
    config = make_config(tmp_path, openai_api_key=key)
    with TestClient(create_app(config)) as client:
        body = get_list(client, "openai", "text")
    assert body["problem"] and "gpt-6.2-sol" in by_id(body)  # the table still shows
    assert caplog.records, "the failure is still logged"
    leaked = key in caplog.text
    assert not leaked, "the OpenAI key reached the log"


def test_google_models_are_built_in_and_priced_from_the_price_table(client, network):
    lists = {kind: get_list(client, "google", kind) for kind in ("text", "image", "video", "speech")}
    assert network.sent == []
    for body in lists.values():
        assert (body["source"], body["fetched_at"], body["problem"]) == ("built_in", None, None)
    text, image, video, speech = (by_id(lists[kind]) for kind in ("text", "image", "video", "speech"))
    assert {"gemini-4-hydrogen", "gemini-4-argon"} <= set(text)
    assert "watches_video" in abilities(text["gemini-4-argon"])  # the default checker
    assert {"gemini-nano-banana-2.1", "gemini-3-pro-image"} <= set(image)
    assert "gemini-3.8-flash-tts" in speech
    for rows in (text, image, speech):
        for model, row in rows.items():
            assert row["rates"] == approx(PRICES[model]), model
    clip = video["gemini-omni-1.2-flash"]["rates"]["per_second_by_resolution"]
    per_token = PRICES["gemini-omni-1.2-flash"]["video_output_per_1m"] / 1e6
    assert clip == approx({res: n * per_token for res, n in VIDEO_TOKENS_PER_SECOND.items()})
    assert clip["720p"] == approx(0.0695, abs=1e-4)


def test_an_unknown_provider_or_kind_is_a_422(client, network):
    for params in ({"provider": "nope", "kind": "text"}, {"provider": "openrouter", "kind": "music"},
                   {"provider": "openai", "kind": "video"},
                   {"provider": "openai_compatible", "kind": "video"}, {"provider": "google"}):
        assert client.get("/api/models", params=params).status_code == 422, params
    assert network.sent == []
