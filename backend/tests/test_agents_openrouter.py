"""O1: the four wording steps run on Google or OpenRouter (docs/14-agents-on-openrouter.md).

No network, no money: an OpenRouter run goes through Pydantic AI's own OpenRouterModel, with
a MockTransport client slipped into `app.agents.base.OpenRouterProvider` (docs/14, Manager
decision 6). Choices where the doc is silent:
- Agent runs set the Settings row directly; the PUT test covers the API's own checks.
- A "big" video for the reviewer is a small file with `reviewer.INLINE_LIMIT_BYTES` lowered.
"""

import asyncio
import base64
import json
from types import SimpleNamespace

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic_ai import models as ai_models
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pytest import approx
from sqlmodel import select

from app import costs
from app.agents import base, planner, reviewer
from app.db import get_settings
from app.main import create_app
from app.models import Clip, CostEvent, Settings, Stage
from conftest import make_config
from fakes import GOOD_REVIEW, PLAN
from test_engine import make_pipeline, queue_video

KEY = "sk-or-test-key-must-never-leak"
SONNET = "anthropic/claude-sonnet-5-5"  # an OpenRouter id the price table does not list
NO_OPENROUTER_KEY = (  # Manager decision 3, word for word
    "No OpenRouter key was found. Add it in Settings, under API keys. The wording steps "
    "set to OpenRouter need it, even in practice mode."
)
OFF_SCALE = {"score": 11, "summary": "Too good to be true."}  # fails Review's 1-10 check
REASON = "Watched and scored the video"


def chat_answer(body: dict, output: dict, cost: float | None, n: int) -> dict:
    """One chat-completions answer carrying `output` the way the request asked for it."""
    usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
    if cost is not None:
        usage["cost"] = cost
    if "tools" in body:  # Gemini ids: structured output is a call to the output tool
        call = {"id": f"call-{n}", "type": "function", "function": {
            "name": body["tools"][0]["function"]["name"], "arguments": json.dumps(output)}}
        finish, message = "tool_calls", {"role": "assistant", "content": None, "tool_calls": [call]}
    else:  # Anthropic ids think, so Pydantic AI asks for JSON text (response_format) instead
        finish, message = "stop", {"role": "assistant", "content": json.dumps(output)}
    return {
        "id": f"gen-{n}", "object": "chat.completion", "created": 1_790_000_000,
        "model": body["model"], "provider": "Google", "usage": usage,
        "choices": [{"index": 0, "finish_reason": finish, "native_finish_reason": "STOP",
                     "message": message}],
    }


@pytest.fixture
def openrouter(monkeypatch):
    """OpenRouter behind a MockTransport. Append (output, cost) to `answers`, given in turn;
    `sent` holds each request's JSON body and headers."""
    fake = SimpleNamespace(sent=[], answers=[])

    def handle(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        fake.sent.append(SimpleNamespace(body=body, headers=request.headers))
        output, cost = fake.answers[min(len(fake.sent), len(fake.answers)) - 1]
        return httpx2.Response(200, json=chat_answer(body, output, cost, len(fake.sent)))

    def provider(**kwargs) -> OpenRouterProvider:
        client = httpx2.AsyncClient(transport=httpx2.MockTransport(handle))
        return OpenRouterProvider(**kwargs, http_client=client)

    monkeypatch.setattr("app.agents.base.OpenRouterProvider", provider)
    monkeypatch.setattr(ai_models, "ALLOW_MODEL_REQUESTS", True)  # the transport above is the only way out
    return fake


def use_roles(session, **roles: tuple[str, str]) -> Settings:
    """Put roles on a provider and model, e.g. planner=("openrouter", SONNET)."""
    settings = get_settings(session)
    for role, (provider, model) in roles.items():
        setattr(settings, f"{role}_provider", provider)
        setattr(settings, f"{role}_model", model)
    session.add(settings)
    session.commit()
    return settings


def review_run(session, config):
    return asyncio.run(base.run_agent(reviewer.agent, "Score this Short", stage=Stage.review,
                                      session=session, config=config, reason=REASON))


def test_build_model_picks_each_roles_provider_and_needs_the_apps_openrouter_key(
        session, tmp_path, monkeypatch, openrouter):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-from-the-shell-must-not-be-used")
    settings = use_roles(session, planner=("openrouter", SONNET))
    with_key = make_config(tmp_path, openrouter_api_key=KEY)
    model = base.build_model("planner", settings, with_key)
    assert isinstance(model, OpenRouterModel) and model.model_name == SONNET
    for role in ("reviewer", "analyst", "helper"):
        assert isinstance(base.build_model(role, settings, with_key), GoogleModel), role

    no_key = make_config(tmp_path)  # the app has no OpenRouter key; the shell's does not count
    with pytest.raises(RuntimeError) as raised:
        asyncio.run(base.run_agent(planner.agent, "Plan a Short", stage=Stage.planning,
                                   session=session, config=no_key, reason="Planned the video"))
    assert str(raised.value) == NO_OPENROUTER_KEY
    assert openrouter.sent == []
    assert session.exec(select(CostEvent)).all() == []


def test_an_openrouter_run_records_one_row_with_every_answers_cost(session, tmp_path, openrouter):
    use_roles(session, reviewer=("openrouter", SONNET))
    openrouter.answers += [(OFF_SCALE, 0.0123), (GOOD_REVIEW, 0.0456)]
    review = review_run(session, make_config(tmp_path, openrouter_api_key=KEY))

    assert review.score == GOOD_REVIEW["score"]
    assert len(openrouter.sent) == 2  # the first answer failed validation, so it asked again
    first = openrouter.sent[0]
    assert first.body["model"] == SONNET
    assert first.body["reasoning"]["effort"] == "high"  # the reviewer's effort in Settings
    assert first.headers["authorization"] == f"Bearer {KEY}"
    assert "x-title" not in first.headers and "http-referer" not in first.headers
    [event] = session.exec(select(CostEvent)).all()
    assert (event.stage, event.model, event.reason) == (Stage.review, SONNET, REASON)
    assert event.cost_usd == approx(0.0123 + 0.0456)
    assert (event.input_tokens, event.output_tokens) == (200, 40)


@pytest.mark.parametrize(("model", "priced_as"), [
    ("google/gemini-4-argon", "gemini-4-argon"),  # the table, at its Google twin's rate
    (SONNET, None),  # not listed: the reserve
])
def test_an_answer_without_a_cost_prices_the_whole_run_from_the_table_or_the_reserve(
        session, tmp_path, openrouter, model, priced_as):
    use_roles(session, reviewer=("openrouter", model))
    openrouter.answers += [(OFF_SCALE, 0.0123), (GOOD_REVIEW, None)]  # the retry gave no cost
    review_run(session, make_config(tmp_path, openrouter_api_key=KEY))

    [event] = session.exec(select(CostEvent)).all()
    assert event.model == model
    if priced_as:  # over both requests' tokens
        rates = costs.PRICES[priced_as]
        expected = (200 * rates["input_per_1m"] + 40 * rates["output_per_1m"]) / 1_000_000
        assert (event.cost_usd, event.reason) == (approx(expected), REASON)
    else:
        assert event.cost_usd == approx(base.TEXT_CALL_RESERVE_USD)
        assert event.reason == REASON + " (OpenRouter gave no cost; estimated)"


def test_the_reviewer_on_openrouter_sends_even_a_big_video_inline(
        session, tmp_path, monkeypatch, openrouter):
    use_roles(session, reviewer=("openrouter", "google/gemini-4-argon"))
    video = queue_video(session, make_pipeline(session))
    video.plan = PLAN
    session.add(video)
    for index, scene in enumerate(PLAN["scenes"]):
        session.add(Clip(video_id=video.id, index=index, prompt=scene["prompt"], seconds=3))
    session.commit()
    final = tmp_path / "final.mp4"
    final.write_bytes(b"pretend this is a long finished Short " * 4)
    monkeypatch.setattr(reviewer, "INLINE_LIMIT_BYTES", 16)  # so this file counts as big

    async def google_upload(*args, **kwargs):
        raise AssertionError("an OpenRouter review used Google's file store")

    monkeypatch.setattr(reviewer, "_upload", google_upload)
    openrouter.answers.append((GOOD_REVIEW, 0.02))
    review = asyncio.run(reviewer.review_video(
        session, video, make_config(tmp_path, openrouter_api_key=KEY), final))

    assert review.score == GOOD_REVIEW["score"]
    [request] = openrouter.sent
    [user] = [m for m in request.body["messages"] if m["role"] == "user"]
    videos = [part["video_url"]["url"] for part in user["content"] if part["type"] == "video_url"]
    assert videos == ["data:video/mp4;base64," + base64.b64encode(final.read_bytes()).decode()]


def test_settings_take_any_openrouter_id_with_a_maker_and_still_price_google_ones(client):
    def put(**fields):
        return client.put("/api/settings", json=fields)

    switched = put(planner_provider="openrouter", planner_model=SONNET)  # both in one PUT
    assert switched.status_code == 200, switched.text
    saved = client.get("/api/settings").json()
    assert (saved["planner_provider"], saved["planner_model"]) == ("openrouter", SONNET)
    assert {saved[f"{role}_provider"] for role in ("reviewer", "analyst", "helper")} == {"google"}
    assert client.put("/api/settings", json=saved).status_code == 200  # the page saves the whole row

    google_role = put(reviewer_model=SONNET)
    assert google_role.status_code == 422 and SONNET in google_role.json()["detail"]
    twin = put(reviewer_model="google/gemini-4-argon")  # priced, but Google takes no maker
    assert twin.status_code == 422
    assert "google/gemini-4-argon" in twin.json()["detail"] and "OpenRouter" in twin.json()["detail"]
    assert put(planner_provider="google").status_code == 422  # back to Google, still unpriced
    no_maker = put(planner_model="gemini-4-hydrogen")  # the planner is still on OpenRouter
    assert no_maker.status_code == 422
    detail = no_maker.json()["detail"]
    assert "OpenRouter" in detail and "Advanced settings" in detail, detail
    assert put(analyst_provider="openrouter").status_code == 422  # it holds a Google id
    assert put(planner_provider="sunra").status_code == 422
    after = client.get("/api/settings").json()
    assert (after["planner_provider"], after["planner_model"]) == ("openrouter", SONNET)
    assert (after["reviewer_model"], after["analyst_provider"]) == ("gemini-4-argon", "google")
    assert after["reviewer_provider"] == "google"

    back = put(planner_provider="google", planner_model="gemini-4-hydrogen")
    assert back.status_code == 200, back.text


def test_status_needs_the_openrouter_key_for_wording_steps_even_in_practice(tmp_path, monkeypatch):
    monkeypatch.setattr("app.media.check_key", lambda config: True)  # no network in tests
    with TestClient(create_app(make_config(tmp_path))) as client:  # no OpenRouter key; practice on
        def checks() -> dict[str, dict]:
            found = client.get("/api/status").json()["checks"]
            assert len(found) == len({c["name"] for c in found}), found  # one check per name
            return {c["name"]: c for c in found}

        def put(**fields) -> None:
            assert client.put("/api/settings", json=fields).status_code == 200, fields

        put(video_provider="openrouter", video_model="google/gemini-omni-1.2-flash")
        assert checks()["openrouter"]["ok"] is True  # media alone in practice: as today

        put(planner_provider="openrouter", planner_model=SONNET)
        found = checks()
        assert found["openrouter"] == {"name": "openrouter", "ok": False, "message": NO_OPENROUTER_KEY}
        assert "gemini" in found  # the other roles, pictures and voices still use Google

        put(reviewer_provider="openrouter", reviewer_model="google/gemini-4-argon",
            analyst_provider="openrouter", analyst_model="google/gemini-4-hydrogen",
            helper_provider="openrouter", helper_model="google/gemini-4-hydrogen",
            image_provider="openrouter", image_model="google/gemini-nano-banana-2.1",
            voice_provider="openrouter", voice_model="google/gemini-3.8-flash-tts")
        assert set(checks()) == {"openrouter", "youtube", "ffmpeg", "disk"}  # nothing uses Google


def test_the_helper_screens_answer_409_with_the_missing_key_message(client, session, openrouter):
    use_roles(session, helper=("openrouter", "google/gemini-4-hydrogen"))  # and no key saved
    asked = client.post("/api/help/ask", json={"question": "How do I set a budget?",
                                               "page": "/settings"})
    suggested = client.post("/api/pipelines/suggest", json={"description": "Cat facts for teens"})

    for answer in (asked, suggested):
        assert answer.status_code == 409, answer.text
        assert answer.json()["detail"] == NO_OPENROUTER_KEY
    assert openrouter.sent == []  # nothing left the process
    assert session.exec(select(CostEvent)).all() == []
