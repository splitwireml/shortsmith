"""Money: the price table, recording a paid call, budget checks, summaries.

Prices are copied from docs/research.md (verified 2026-11-22) and OpenAI's
pricing pages (read 2026-11-27 and 2026-11-30) into PRICES. Any other model is
priced from the price store, Settings.model_prices, filled when it is picked
from a provider's list (docs/15-model-picker.md). Days and months are UTC,
matching how CostEvent.created_at is stored.
"""

import calendar
from datetime import UTC, date, datetime

from sqlalchemy import func
from sqlmodel import Session, select

from app import db
from app.models import (
    CostEvent,
    Pipeline,
    Settings,
    Snapshot,
    Stage,
    UnitKind,
    Video,
    is_on_youtube,
    latest_snapshot,
)

# Dollars per 1M tokens (research sections 1 and 3). Argon uses the
# post-2026-12-01 rate from day one, so the ledger never understates.
PRICES: dict[str, dict[str, float]] = {
    "gemini-4-hydrogen": {"input_per_1m": 1.50, "output_per_1m": 7.50},
    "gemini-4-argon": {"input_per_1m": 4.00, "output_per_1m": 20.00},
    "gemini-omni-1.2-flash": {
        "input_per_1m": 1.50,
        "output_per_1m": 9.00,  # text out
        "video_output_per_1m": 12.00,  # video out; ~$0.07/s at 720p
    },
    # Per finished image at the smallest standard size (research section 2).
    "gemini-nano-banana-2.1": {"per_image": 0.0336},
    "gemini-3.1-flash-image": {"per_image": 0.067},
    "gemini-3.1-flash-lite-image": {"per_image": 0.0336},
    "gemini-3-pro-image": {"per_image": 0.134},
    # Speech (research section 8): the 2027-01-01 rates from day one,
    # like Argon, so the ledger never understates.
    "gemini-3.8-flash-tts": {"input_per_1m": 1.00, "audio_output_per_1m": 18.00},
    # OpenAI text models (docs/research-model-discovery.md C2, read 2026-11-30), at the
    # short-context rates: our prompts are far below the 272K tokens where they rise.
    "gpt-6.2-astra": {"input_per_1m": 8.00, "output_per_1m": 40.00},
    "gpt-6.2-sol": {"input_per_1m": 2.00, "output_per_1m": 10.00},
    "gpt-6.1-terra": {"input_per_1m": 1.00, "output_per_1m": 5.00},
    "gpt-6-luna": {"input_per_1m": 0.10, "output_per_1m": 0.50},
    "gpt-6-sol": {"input_per_1m": 2.00, "output_per_1m": 10.00},
    "gpt-6-astra": {"input_per_1m": 10.00, "output_per_1m": 50.00},
    "gpt-5.4-mini": {"input_per_1m": 0.75, "output_per_1m": 4.50},
    "gpt-5-nano": {"input_per_1m": 0.05, "output_per_1m": 0.40},
    "gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60},
    # OpenAI, read 2026-11-27 off developers.openai.com/api/docs/pricing ($30/1M image
    # output tokens) and the cost calculator in developers.openai.com/api/docs/guides/
    # image-generation: one 1152x2048 picture at quality high, as we ask, is 1,413 output
    # tokens = $0.0424. Input is $8/1M for pictures and $5/1M for text; all of it is
    # charged at $8, from the answer's usage, so the ledger never understates.
    "gpt-image-2.6-sunburst": {"per_image": 0.0424, "input_per_1m": 8.00},
    # $0.60/1M text in, $12/1M audio out. OpenAI counts 20 audio tokens a second
    # (1 per 50 ms, its realtime cost guide); our 25 a second overstates that by a
    # quarter, which covers the text input no answer reports.
    "gpt-4o-mini-tts": {"input_per_1m": 0.60, "audio_output_per_1m": 12.00},
}
# Flare and the 2.5 pair cost what 2.6 sunburst does, token for token (research C2).
PRICES.update(
    {
        model: PRICES["gpt-image-2.6-sunburst"]
        for model in ("gpt-image-2.6-flare", "gpt-image-2.5-sunburst", "gpt-image-2.5-flare")
    }
)
# The same Gemini models through OpenRouter or Sunra, priced as their Google twins: for
# the up-front budget check, and for answers that carry no cost of their own (OpenRouter
# speech, Sunra pictures, a wording step's answer without one). Every other answer's own
# cost is what the ledger records.
PRICES.update(
    {
        f"google/{twin}": PRICES[twin]
        for twin in (
            "gemini-4-hydrogen",
            "gemini-4-argon",
            "gemini-omni-1.2-flash",
            "gemini-nano-banana-2.1",
            "gemini-3.8-flash-tts",
        )
    }
)

# Video output tokens for one second, by resolution (research section 1).
VIDEO_TOKENS_PER_SECOND = {"360p": 1931, "720p": 5792, "1080p": 8688, "4k": 17376}

# Speech output tokens for one second of audio (research section 8).
AUDIO_TOKENS_PER_SECOND = 25

# ponytail: flat reserve for one call whose real token cost is cents
# and unknowable before the call (planning, review, designing a
# voice), so reserve a dime instead of estimating.
TEXT_RESERVE_USD = 0.10

# ponytail: flat reserve for one line the narrator speaks on another provider's
# voice (a few seconds of speech is about a cent), instead of estimating it.
SPEECH_RESERVE_USD = 0.02


class BudgetExceeded(Exception):
    """The next paid step would break a budget; the message is for the user."""


def _as_utc(moment: datetime) -> datetime:
    # SQLite hands some datetimes back without a timezone; they are UTC.
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def rates_for(model: str, model_prices: dict[str, dict]) -> dict | None:
    """The hand-checked table first (it never understates), then the price store."""
    if model in PRICES:
        return PRICES[model]
    return model_prices.get(model, {}).get("rates") or None


def can_price(slot: str, rates: dict) -> bool:
    """Whether these rates price what a slot makes, as _price reads them: a clip by
    the second or by video token, a picture each, speech by the second or by audio
    token, and a wording step's tokens both ways."""
    if slot == "video":
        return any(key in rates for key in ("per_second", "per_second_by_resolution",
                                            "video_output_per_1m"))
    if slot == "image":
        return "per_image" in rates
    if slot == "voice":
        return "per_second" in rates or "audio_output_per_1m" in rates
    return "input_per_1m" in rates and "output_per_1m" in rates


def _per_second(model: str, rates: dict, resolution: str | None) -> float:
    """Dollars a second of clip at this size. A size the store does not list costs
    `per_second`, else the dearest size listed, so it never understates."""
    by_size = rates.get("per_second_by_resolution") or {}
    if resolution in by_size:
        return by_size[resolution]
    if "per_second" in rates:
        return rates["per_second"]
    if by_size:
        return max(by_size.values())
    tokens_per_second = VIDEO_TOKENS_PER_SECOND.get((resolution or "").lower())
    if tokens_per_second is None or "video_output_per_1m" not in rates:
        raise ValueError(
            f"Video cannot be priced for model {model!r} at resolution {resolution!r}."
        )
    return tokens_per_second * rates["video_output_per_1m"] / 1_000_000


def _price(
    model: str,
    *,
    resolution: str | None,
    input_tokens: int,
    output_tokens: int,
    units: float,
    unit_kind: UnitKind,
    model_prices: dict[str, dict],
) -> float:
    rates = rates_for(model, model_prices)
    if rates is None:
        raise ValueError(f"No price is listed for the model {model!r}. Add it to app/costs.py.")
    cost = input_tokens * rates.get("input_per_1m", 0.0) / 1_000_000
    cost += output_tokens * rates.get("output_per_1m", 0.0) / 1_000_000
    if unit_kind == UnitKind.video_seconds:
        cost += units * _per_second(model, rates, resolution)
    elif unit_kind == UnitKind.images:
        if "per_image" not in rates:
            raise ValueError(f"No per-image price is listed for the model {model!r}.")
        cost += units * rates["per_image"]
    elif unit_kind == UnitKind.audio_seconds:
        if "per_second" in rates:
            cost += units * rates["per_second"]
        elif "audio_output_per_1m" in rates:
            cost += units * AUDIO_TOKENS_PER_SECOND * rates["audio_output_per_1m"] / 1_000_000
        else:
            raise ValueError(f"No audio price is listed for the model {model!r}.")
    return cost


def record(
    session: Session,
    *,
    stage: Stage | str,
    model: str,
    reason: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    units: float = 0,
    unit_kind: UnitKind | str = UnitKind.tokens,
    video: Video | None = None,
    pipeline: Pipeline | None = None,
    free: bool = False,
    resolution: str | None = None,
    cost_usd: float | None = None,
) -> CostEvent:
    """Write one cost event and commit at once (C1).

    Committing here is the point: if the stage that called us fails later
    and rolls back, money that was really spent stays in the ledger.
    Saving progress alongside is what lets a later Retry keep finished
    clips instead of paying for them again (V4).

    `free` is practice media only (V5): the step still happened, so the
    units and reason are recorded, at $0. Text agents never pass it.

    `resolution` is required for video seconds: the size the clip was
    requested at, so editing the recipe mid-call cannot reprice it.

    `cost_usd` is the provider's own figure for the call, when its answer
    gave one; it is recorded as it is, and the price table is not asked.
    """
    # Convert once, up front: a mistyped stage or unit kind fails here
    # instead of skipping a charge or writing a row nothing can read.
    stage = stage if isinstance(stage, Stage) else Stage(stage)
    kind = unit_kind if isinstance(unit_kind, UnitKind) else UnitKind(unit_kind)
    if free:
        cost = 0.0
    elif cost_usd is not None:
        cost = cost_usd
    else:
        cost = _price(
            model,
            resolution=resolution,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            units=units,
            unit_kind=kind,
            model_prices=db.get_settings(session).model_prices,
        )
    event = CostEvent(
        stage=stage,
        model=model,
        reason=reason,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        units=units,
        unit_kind=kind,
        cost_usd=cost,
        video_id=video.id if video is not None else None,
        pipeline_id=(
            pipeline.id if pipeline is not None else video.pipeline_id if video is not None else None
        ),
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


def estimate_video_usd(settings: Settings, seconds: float, resolution: str) -> float:
    """What `seconds` of video at `resolution` will cost, for the pre-spend budget check (C3)."""
    return _price(
        settings.video_model,
        resolution=resolution,
        input_tokens=0,
        output_tokens=0,
        units=seconds,
        unit_kind=UnitKind.video_seconds,
        model_prices=settings.model_prices,
    )


def estimate_image_usd(settings: Settings) -> float:
    """What one picture will cost, for the pre-spend budget check (C3)."""
    return _price(
        settings.image_model,
        resolution=None,
        input_tokens=0,
        output_tokens=0,
        units=1,
        unit_kind=UnitKind.images,
        model_prices=settings.model_prices,
    )


def _sum_where(session: Session, *where) -> float:
    total = session.exec(
        select(func.coalesce(func.sum(CostEvent.cost_usd), 0.0)).where(*where)
    ).one()
    return float(total)


def _spent_this_month(session: Session) -> float:
    """The one definition of monthly spend: the current UTC month."""
    today = datetime.now(UTC).date()
    start = datetime(today.year, today.month, 1, tzinfo=UTC)
    next_start = (
        datetime(today.year + 1, 1, 1, tzinfo=UTC)
        if today.month == 12
        else datetime(today.year, today.month + 1, 1, tzinfo=UTC)
    )
    return _sum_where(session, CostEvent.created_at >= start, CostEvent.created_at < next_start)


def check_budget(session: Session, video: Video | None, upcoming_usd: float = 0) -> None:
    """Refuse before spending if a cap would be exceeded (C3).

    Raises BudgetExceeded with a plain sentence; reaching a cap exactly
    is allowed. Budgets are read from the Settings row on every call.
    """
    settings = db.get_settings(session)
    if video is not None:
        spent_on_video = _sum_where(session, CostEvent.video_id == video.id)
        if spent_on_video + upcoming_usd > settings.per_video_cap_usd:
            raise BudgetExceeded(
                f"This video has already cost ${spent_on_video:.2f}. Spending about "
                f"${upcoming_usd:.2f} more would go over the "
                f"${settings.per_video_cap_usd:.2f} limit for one video, so nothing was spent."
            )
    spent_this_month = _spent_this_month(session)
    if spent_this_month + upcoming_usd > settings.monthly_budget_usd:
        raise BudgetExceeded(
            f"You have spent ${spent_this_month:.2f} this month. Spending about "
            f"${upcoming_usd:.2f} more would go over your "
            f"${settings.monthly_budget_usd:.2f} monthly budget, so nothing was spent."
        )


def summary(session: Session, start: date, end: date) -> dict:
    """Totals for the costs page (C2); start and end are inclusive UTC dates.

    The month figures always describe the current month, whatever range
    was asked for: the page shows both side by side.
    """
    events = session.exec(select(CostEvent)).all()
    in_range = [e for e in events if start <= _as_utc(e.created_at).date() <= end]

    by_stage = {stage.value: 0.0 for stage in Stage}
    by_pipeline: dict[int | None, float] = {}
    by_day: dict[str, float] = {}
    by_video: dict[int, float] = {}
    for e in in_range:
        by_stage[e.stage.value] = by_stage.get(e.stage.value, 0.0) + e.cost_usd
        by_pipeline[e.pipeline_id] = by_pipeline.get(e.pipeline_id, 0.0) + e.cost_usd
        day = _as_utc(e.created_at).date().isoformat()
        by_day[day] = by_day.get(day, 0.0) + e.cost_usd
        if e.video_id is not None:
            by_video[e.video_id] = by_video.get(e.video_id, 0.0) + e.cost_usd

    pipelines = {p.id: p.name for p in session.exec(select(Pipeline)).all()}
    videos = {v.id: v for v in session.exec(select(Video)).all()}

    snapshots: dict[int, list[Snapshot]] = {}
    for snap in session.exec(select(Snapshot)).all():
        snapshots.setdefault(snap.video_id, []).append(snap)
    # Spend counts for every video actually on YouTube, views only
    # where a snapshot exists yet; the ratio stays empty until some
    # views are known. Practice charges stay in the totals above.
    published_spend = 0.0
    latest_views = 0
    for video_id, usd in by_video.items():
        video = videos.get(video_id)
        if video is None or not is_on_youtube(video):
            continue
        published_spend += usd
        latest = latest_snapshot(snapshots.get(video_id, []))
        if latest is not None:
            # Its views are a running total, not an increment.
            latest_views += latest.views
    cost_per_view = published_spend / latest_views if latest_views else None

    today = datetime.now(UTC).date()
    spent = _spent_this_month(session)
    days_in_month = calendar.monthrange(today.year, today.month)[1]

    return {
        "total_usd": sum(e.cost_usd for e in in_range),
        "by_stage": by_stage,
        "by_pipeline": [
            {"pipeline_id": pid, "name": pipelines.get(pid) if pid is not None else None, "usd": usd}
            for pid, usd in sorted(by_pipeline.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))
        ],
        "by_day": [{"day": day, "usd": by_day[day]} for day in sorted(by_day)],
        "by_video": [
            {
                "video_id": vid,
                "title": videos[vid].title if vid in videos else None,
                "usd": by_video[vid],
            }
            for vid in sorted(by_video)
        ],
        "cost_per_view": cost_per_view,
        "month": {
            "spent_usd": spent,
            "budget_usd": db.get_settings(session).monthly_budget_usd,
            "projected_usd": spent / today.day * days_in_month,
        },
    }
