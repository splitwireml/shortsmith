"""The canned model lists (docs/15, Manager decisions 6 and 31): one fake that
answers every provider's list endpoints from tests/catalog, shared by
tests/test_catalog.py and the practice server, so neither touches the network.

On the practice server your own server's list always fails (the reviewer walk's
step 5): only the three providers' own hosts are answered there.
"""

import json
from pathlib import Path

import httpx

CANNED = Path(__file__).parent / "catalog"
OPENAI_KEY = "sk-openai-test-key-must-stay-at-openai"
OPENROUTER_LISTS = {"/api/v1/videos/models": "openrouter_videos_models.json",
                    "/api/v1/images/models": "openrouter_images_models.json",
                    "/api/v1/audio/speech/models": "openrouter_audio_speech_models.json"}
_PROVIDERS = ("openrouter.ai", "api.sunra.ai", "api.openai.com")


def canned(name: str) -> dict:
    return json.loads((CANNED / name).read_text())


def missing(url: httpx.URL) -> httpx.Response:
    return httpx.Response(404, json={"error": f"Cannot GET {url.path}"})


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


def practice_catalogues(request: httpx.Request) -> httpx.Response:
    """The practice server's lists: the canned ones, but your own server's list
    fails (decision 31), whatever address was typed in for it."""
    if request.url.host not in _PROVIDERS:
        return missing(request.url)
    return catalogues(request)


def answer_lists_offline(answer=catalogues) -> None:
    """Make the transport under every httpx.AsyncClient answer from the canned
    files instead of the network (decision 6). The practice server calls this;
    tests patch the same point per test, so they can watch what was sent."""

    async def handle(self, request):
        return answer(request)

    httpx.AsyncHTTPTransport.handle_async_request = handle
