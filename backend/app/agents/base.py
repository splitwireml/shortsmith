"""One path for every text-agent call: build the model, run, record the cost.

The agents themselves are module-level objects with no model attached, so
importing them needs no key and tests can override them. Each run passes
the model named in Settings, on any of the five providers (docs/14, docs/15);
a test override still wins over that, and the run is billed as the Settings
model either way.
"""

from collections.abc import Sequence
from typing import TypeVar

from pydantic_ai import Agent, ModelMessage, ModelResponse
from pydantic_ai.messages import UserContent
from pydantic_ai.models import Model
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.settings import ModelSettings
from sqlmodel import Session

from app import costs, db, providers
from app.config import Config
from app.models import Pipeline, Settings, Stage, Video

OutputT = TypeVar("OutputT")

# Which Settings role pays for each stage.
_ROLE_FOR_STAGE = {
    Stage.planning: "planner",
    Stage.review: "reviewer",
    Stage.analytics: "analyst",
    Stage.help: "helper",
}

# ponytail: flat reserve for one text call. Help and analyst calls cost
# cents and are unknowable in advance, so reserve a nickel and let the
# monthly cap still be a cap (C3). The video stages reserve their own
# upcoming spend in pipeline.py and are not re-checked here.
TEXT_CALL_RESERVE_USD = 0.05
_BUDGET_CHECKED_STAGES = {Stage.analytics, Stage.help}

# Sunra's text models answer OpenAI-style chat on their own host (research B3).
SUNRA_LLM_URL = "https://api-llm.sunra.ai/v1"
# Pydantic AI's `thinking` is left out for these: a server may reject it, so the
# server sets the effort.
_SERVER_SETS_EFFORT = {"sunra", "openai_compatible"}


def no_key_message(provider: str) -> str:
    """Not providers.no_key_message: practice mode does not help here, since the
    wording steps call for real in practice mode too."""
    name = providers.NAMES[provider]
    return (
        f"No {name} key was found. Add it in Settings, under API keys. The wording steps "
        f"set to {name} need it, even in practice mode."
    )


class NotSetUp(RuntimeError):
    """A wording step's provider has no key, or your own server no address. Its own
    class so the help screens can show this message instead of a generic one."""


def _key(provider: str, config: Config) -> str:
    # Checked here: each Pydantic AI provider would fall back to a shell variable.
    key = providers.api_key(provider, config)
    if not key:
        raise NotSetUp(no_key_message(provider))
    return key


def build_model(role: str, settings: Settings, config: Config) -> Model:
    provider = getattr(settings, f"{role}_provider")
    model = getattr(settings, f"{role}_model")
    if provider == "openrouter":
        return OpenRouterModel(model, provider=OpenRouterProvider(api_key=_key(provider, config)))
    if provider == "openai":
        # Responses, not Chat: GPT-6 refuses tools on Chat Completions while it reasons.
        # The address is given, or OpenAIProvider would read OPENAI_BASE_URL.
        openai = OpenAIProvider(base_url=providers.OPENAI_URL, api_key=_key(provider, config))
        return OpenAIResponsesModel(model, provider=openai)
    if provider == "sunra":
        address, key = SUNRA_LLM_URL, _key(provider, config)
    elif provider == "openai_compatible":
        address = config.openai_compatible_base_url
        if not address:
            raise NotSetUp(providers.NO_SERVER_ADDRESS)
        key = providers.api_key(provider, config) or None  # many local servers need none
    else:
        return GoogleModel(
            model, provider=GoogleProvider(api_key=config.gemini_api_key.get_secret_value())
        )
    # Both speak OpenAI-style chat. This provider never sends OPENAI_API_KEY anywhere.
    server = OpenAICompatibleProvider(provider, base_url=address, api_key=key)
    return OpenAIChatModel(model, provider=server)


def _openrouter_cost(messages: list[ModelMessage]) -> float | None:
    """OpenRouter's own figure for a run: the sum over every answer, since a run
    can ask more than once (an output retry). None if any answer gave none."""
    answer_costs = [
        (message.provider_details or {}).get("cost")
        for message in messages
        if isinstance(message, ModelResponse)
    ]
    if not answer_costs or None in answer_costs:
        return None
    return sum(answer_costs)


async def run_agent(
    agent: Agent[None, OutputT],
    prompt: str | Sequence[UserContent],
    *,
    stage: Stage,
    session: Session,
    config: Config,
    reason: str,
    video: Video | None = None,
    pipeline: Pipeline | None = None,
) -> OutputT:
    """Run one agent call and write its cost event from the usage numbers."""
    settings = db.get_settings(session)
    if stage in _BUDGET_CHECKED_STAGES:
        # No video to charge against: this checks the monthly cap only.
        costs.check_budget(session, None, upcoming_usd=TEXT_CALL_RESERVE_USD)
    role = _ROLE_FOR_STAGE[stage]
    provider = getattr(settings, f"{role}_provider")
    model = getattr(settings, f"{role}_model")
    effort = getattr(settings, f"{role}_effort")
    result = await agent.run(
        prompt,
        model=build_model(role, settings, config),
        model_settings=None if provider in _SERVER_SETS_EFFORT else ModelSettings(thinking=effort),
    )
    cost_usd = None
    if provider == "openrouter":
        cost_usd = _openrouter_cost(result.all_messages())
        # ponytail: should not happen, every answer carries its cost (research §A4); a
        # free model's 0 lands here too, as Pydantic AI drops it. A priced id (the table
        # or the price store) is priced from it; any other gets the flat reserve.
        if cost_usd is None and costs.rates_for(model, settings.model_prices) is None:
            cost_usd = TEXT_CALL_RESERVE_USD
            reason += " (OpenRouter gave no cost; estimated)"
    # Pydantic AI's Google mapping already counts thinking tokens in
    # output_tokens (its price extractor sums candidates + thoughts into
    # output_tokens; details["thoughts_tokens"] is the same count again).
    # Thinking is billed as output, so record output_tokens as it stands —
    # adding thoughts_tokens here would charge for them twice.
    costs.record(
        session,
        stage=stage,
        model=model,
        reason=reason,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        video=video,
        pipeline=pipeline,
        cost_usd=cost_usd,
    )
    return result.output
