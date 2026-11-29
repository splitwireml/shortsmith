"""M1: the wording steps on every provider (docs/15-model-picker.md, "Providers and keys",
"Wording steps on every provider", "Tests" -> M1 and Manager decision 4).

No network, no money: OpenAI, Sunra and your own server run through Pydantic AI's own OpenAI
classes, and the OpenAI SDK sends through httpx2. A test stands in for every server by patching
`httpx2.AsyncHTTPTransport.handle_async_request`, so the seam does not depend on how
`build_model` builds its provider. Choices where the doc is silent:
- Runs use the helper's "ask" agent: its output is plain text, so one canned answer fits both
  Chat Completions and Responses.
- Agent runs set the Settings row directly, `model_prices` included; the PUT tests in
  test_model_prices.py cover the API's own checks.
- A missing key is O1's message with the provider's name in place of "OpenRouter".
- Your own server's status check is named `openai_compatible`, like every other provider's.
"""

import asyncio
import json
from types import SimpleNamespace

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic_ai import models as ai_models
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pytest import approx
from sqlmodel import select

from app.agents import base, helper
from app.db import get_settings
from app.main import create_app
from app.models import CostEvent, Stage
from conftest import make_config

OPENAI_URL = "https://api.openai.com/v1"
SUNRA_LLM = "https://api-llm.sunra.ai/v1"
SERVER = "http://127.0.0.1:11434/v1"  # your own server, such as Ollama
ELSEWHERE = "https://proxy.example.test/v1"  # an OPENAI_BASE_URL that is not OpenAI's
OPENAI_KEY = "sk-openai-test-key-must-never-reach-your-server"
SHELL_OPENAI_KEY = "sk-shell-openai-key-must-never-be-sent"
SUNRA_KEY = "sunra-test-key-must-never-leak"
SERVER_KEY = "own-server-test-key"
KEYS = {"openai_api_key": OPENAI_KEY, "sunra_api_key": SUNRA_KEY,
        "openai_compatible_base_url": SERVER, "openai_compatible_api_key": SERVER_KEY}
SONNET = "anthropic/claude-sonnet-5-5"  # on Sunra's list; it thinks, so `thinking` would be sent
R1 = "deepseek/deepseek-r1"  # on your own server; it thinks too
PRICES = {  # the price store: (input, output) dollars per 1M tokens
    SONNET: (3.00, 15.00),
    R1: (0.20, 0.80),
    "gpt-6.2-sol": (2.00, 10.00),  # not in the store: costs.PRICES, research C2
}
ANSWER = "Open Settings and set a monthly budget."
REASON = "Answered a help question"


def no_key(name: str) -> str:
    return (f"No {name} key was found. Add it in Settings, under API keys. The wording steps "
            f"set to {name} need it, even in practice mode.")


def entry(model: str) -> dict:
    rates = {"input_per_1m": PRICES[model][0], "output_per_1m": PRICES[model][1]}
    return {"rates": rates, "name": model, "price_text": "", "source": "you"}


def chat_answer(body: dict) -> dict:
    return {
        "id": "chat-1", "object": "chat.completion", "created": 1_790_000_000,
        "model": body["model"],
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": ANSWER}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    }


def responses_answer(body: dict) -> dict:
    return {
        "id": "resp-1", "object": "response", "created_at": 1_790_000_000,
        "model": body["model"], "status": "completed",
        "output": [{"type": "message", "id": "msg-1", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": ANSWER, "annotations": []}]}],
        "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                  "input_tokens_details": {"cached_tokens": 0},
                  "output_tokens_details": {"reasoning_tokens": 0}},
    }


@pytest.fixture
def servers(monkeypatch):
    """Every OpenAI-style server, answered in process. Each request lands in the list."""
    sent: list[SimpleNamespace] = []

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        sent.append(SimpleNamespace(url=str(request.url), headers=request.headers, body=body))
        responses = request.url.path.endswith("/responses")
        return httpx2.Response(200, json=responses_answer(body) if responses else chat_answer(body))

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle)
    monkeypatch.setattr(ai_models, "ALLOW_MODEL_REQUESTS", True)  # the handler above is the only way out
    return sent


def use_roles(session, **roles: tuple[str, str]):
    """Put roles on a provider and model, with every test model in the price store."""
    settings = get_settings(session)
    for role, (provider, model) in roles.items():
        setattr(settings, f"{role}_provider", provider)
        setattr(settings, f"{role}_model", model)
    settings.helper_effort = "high"
    settings.model_prices = {model: entry(model) for model in (SONNET, R1)}
    session.add(settings)
    session.commit()
    return settings


def ask(session, config) -> str:
    return asyncio.run(base.run_agent(helper.ask_agent, "How do I set a budget?",
                                      stage=Stage.help, session=session, config=config,
                                      reason=REASON))


def test_build_model_builds_each_providers_model_and_openai_always_goes_to_openai(
        session, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", ELSEWHERE)  # OpenAIProvider reads it when given no address
    config = make_config(tmp_path, openai_base_url=ELSEWHERE, **KEYS)
    settings = use_roles(session, planner=("openai", "gpt-6.2-sol"), analyst=("sunra", SONNET),
                         helper=("openai_compatible", R1))
    built = {role: base.build_model(role, settings, config)
             for role in ("planner", "analyst", "helper")}

    assert isinstance(built["planner"], OpenAIResponsesModel)  # GPT-6 refuses tools on Chat
    assert isinstance(built["planner"].provider, OpenAIProvider)
    for role in ("analyst", "helper"):  # not OpenAIProvider, which keeps OpenAI-only flags
        assert isinstance(built[role], OpenAIChatModel), role
        assert isinstance(built[role].provider, OpenAICompatibleProvider), role
    assert {role: (m.model_name, m.base_url.rstrip("/"), m.client.api_key)
            for role, m in built.items()} == {
        "planner": ("gpt-6.2-sol", OPENAI_URL, OPENAI_KEY),
        "analyst": (SONNET, SUNRA_LLM, SUNRA_KEY),
        "helper": (R1, SERVER, SERVER_KEY),
    }
    assert isinstance(base.build_model("reviewer", settings, config), GoogleModel)

    monkeypatch.setenv("OPENAI_API_KEY", SHELL_OPENAI_KEY)  # the shell's key does not count
    nothing = make_config(tmp_path)  # no keys, no address
    for role, name in (("planner", "OpenAI"), ("analyst", "Sunra")):
        with pytest.raises(RuntimeError) as raised:
            base.build_model(role, settings, nothing)
        assert str(raised.value) == no_key(name)
    with pytest.raises(RuntimeError) as raised:
        base.build_model("helper", settings, nothing)
    assert "Add your server's address under API keys." in str(raised.value)


@pytest.mark.parametrize(("provider", "model", "url", "key"), [
    ("openai", "gpt-6.2-sol", f"{OPENAI_URL}/responses", OPENAI_KEY),
    ("sunra", SONNET, f"{SUNRA_LLM}/chat/completions", SUNRA_KEY),
    ("openai_compatible", R1, f"{SERVER}/chat/completions", SERVER_KEY),
])
def test_a_wording_step_runs_on_each_provider_and_records_tokens_times_its_price(
        session, tmp_path, servers, provider, model, url, key):
    use_roles(session, helper=(provider, model))
    assert ask(session, make_config(tmp_path, **KEYS)) == ANSWER

    [request] = servers
    assert (request.url, request.body["model"]) == (url, model)
    assert request.headers["authorization"] == f"Bearer {key}"
    if provider == "openai":  # the shared `thinking` setting, from the helper's effort
        assert request.body["reasoning"]["effort"] == "high"
    else:  # not sent: a server may reject it
        assert "reasoning_effort" not in request.body and "reasoning" not in request.body
    [event] = session.exec(select(CostEvent)).all()
    assert (event.stage, event.model, event.reason) == (Stage.help, model, REASON)
    assert (event.input_tokens, event.output_tokens) == (100, 20)
    rate_in, rate_out = PRICES[model]
    assert event.cost_usd == approx((100 * rate_in + 20 * rate_out) / 1_000_000)


@pytest.mark.parametrize("server_key", ["", SERVER_KEY])
def test_the_openai_key_never_goes_to_your_own_server(
        session, tmp_path, monkeypatch, servers, server_key):
    monkeypatch.setenv("OPENAI_API_KEY", SHELL_OPENAI_KEY)  # the OpenAI SDK reads it when given no key
    config = make_config(tmp_path, openai_api_key=OPENAI_KEY, openai_compatible_base_url=SERVER,
                         openai_compatible_api_key=server_key)
    use_roles(session, helper=("openai_compatible", R1))
    assert ask(session, config) == ANSWER  # many local servers need no key at all

    [request] = servers
    assert request.url == f"{SERVER}/chat/completions"
    for secret in (OPENAI_KEY, SHELL_OPENAI_KEY):
        assert all(secret not in value for value in request.headers.values()), request.headers
    if server_key:
        assert request.headers["authorization"] == f"Bearer {server_key}"


def test_an_old_custom_openai_base_url_becomes_your_servers_address(tmp_path):
    def server(**fields) -> str:
        return make_config(tmp_path, **fields).openai_compatible_base_url

    assert server(openai_base_url=SERVER) == SERVER  # as an old .env line left it
    # An address saved for your own server wins.
    assert server(openai_base_url=SERVER, openai_compatible_base_url=ELSEWHERE) == ELSEWHERE
    assert server(openai_base_url=OPENAI_URL) == ""  # OpenAI's own address is no server of yours


def test_status_needs_each_wording_steps_key_and_your_servers_address_even_in_practice(
        tmp_path, monkeypatch):
    monkeypatch.setattr("app.media.check_key", lambda config: True)  # no network in tests
    config = make_config(tmp_path)  # no keys, no address; practice on
    with TestClient(create_app(config)) as client:
        def checks() -> dict[str, dict]:
            found = client.get("/api/status").json()["checks"]
            assert len(found) == len({c["name"] for c in found}), found  # one check per name
            return {c["name"]: c for c in found}

        saved = client.put("/api/settings", json={
            "planner_provider": "openai", "planner_model": "gpt-6.2-sol",
            "analyst_provider": "sunra", "analyst_model": SONNET,
            "helper_provider": "openai_compatible", "helper_model": R1,
            "model_prices": {SONNET: entry(SONNET), R1: entry(R1)}})
        assert saved.status_code == 200, saved.text
        found = checks()
        assert found["openai"] == {"name": "openai", "ok": False, "message": no_key("OpenAI")}
        assert found["sunra"] == {"name": "sunra", "ok": False, "message": no_key("Sunra")}
        server = found["openai_compatible"]
        assert server["ok"] is False
        assert "Add your server's address under API keys." in server["message"], server

        config.openai_compatible_base_url = SERVER  # saved under API keys; its key stays optional
        assert checks()["openai_compatible"]["ok"] is True
