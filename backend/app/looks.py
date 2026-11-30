"""Look pictures: two general sample pictures per recipe (docs/16-look-pictures.md).

One shows the kind of place these videos happen in, the other a sheet of
six example characters. Each make writes a new file under `looks/`; the
recipe saves only the key in use. A carry-forward sends the current
picture as its one reference with the change the user typed. Unlike
characters and settings, look pictures work with every image provider:
`media.generate_image` already routes by `settings.image_provider`.
"""

import re
import uuid

from sqlmodel import Session

from app import costs, media
from app.config import Config
from app.models import CostEvent, Pipeline, Settings, Stage, UnitKind
from app.storage import Storage

_LOOK_KEY = re.compile(r"looks/[0-9a-f]{32}(-practice)?\.png")


def is_look_key(key: str | None) -> bool:
    """Whether this is a key this module made. These keys are read from
    disk and sent to a provider, so the pattern is the trust boundary."""
    return isinstance(key, str) and _LOOK_KEY.fullmatch(key) is not None


def _join(*parts: str) -> str:
    return " ".join(part.strip() for part in parts if part and part.strip())


def _new_prompt(kind: str, art_style: str, words: str) -> str:
    if kind == "cast":
        return _join(
            art_style,
            "A character sheet: six different example characters in a grid of "
            "2 columns and 3 rows, each full body on a plain background, "
            "facing the camera, not touching.",
            f"How they differ: {words}" if words.strip() else "",
            "No text or labels.",
        )
    return _join(
        art_style,
        "An example scene of the kind of place these videos happen in.",
        words,
        "No people. No text. Vertical.",
    )


def _change_prompt(kind: str, art_style: str, change: str) -> str:
    keep = "Keep everything else as it is: the art style, colours, light and layout"
    if kind == "cast":
        keep += ", and the grid of six characters"
    return _join(
        art_style,
        f"The same picture with one change: {change.strip()}. {keep}.",
    )


async def make_look(
    session: Session,
    *,
    kind: str,
    art_style: str,
    words: str,
    change: str,
    references: list[bytes],
    pipeline: Pipeline | None,
    settings: Settings,
    config: Config,
) -> tuple[str, CostEvent]:
    """Make one look picture under a new key and record it at stage `look`.

    A source picture in `references` makes this a carry-forward. The
    caller has already refused what cannot be made. A picture that was
    paid for but never arrived is still recorded, like a clip (C1);
    ordinary refusals store and record nothing.
    """
    practice = settings.practice_mode
    upcoming = 0.0 if practice else costs.estimate_image_usd(settings)
    costs.check_budget(session, None, upcoming_usd=upcoming)
    prompt = (
        _change_prompt(kind, art_style, change)
        if references
        else _new_prompt(kind, art_style, words)
    )
    reason = "Look picture — characters" if kind == "cast" else "Look picture — places"
    if references:
        reason += ", changed"
    try:
        result = await media.generate_image(
            prompt, references=references, settings=settings, config=config
        )
    except media.PaidButNotDelivered as exc:
        # The picture was charged for but its file never arrived:
        # the ledger still records it (C1), then the make fails.
        costs.record(
            session,
            stage=Stage.look,
            model=settings.image_model,
            reason=f"{reason} (paid for, but the file never arrived)",
            input_tokens=exc.input_tokens,
            units=1.0,
            unit_kind=UnitKind.images,
            cost_usd=exc.cost_usd,
            free=practice,
            pipeline=pipeline,
        )
        raise
    key = f"looks/{uuid.uuid4().hex}{'-practice' if practice else ''}.png"
    # ponytail: look files of a recipe that was never saved stay in looks/
    # (about 1 MB each). Add a sweep if the folder ever matters.
    Storage(config.media_dir).put(key, result.data)
    # ponytail: a new recipe's look pictures stay recipe-less in the ledger
    # (they count in the month, not per recipe); attach them on save if
    # the owner asks.
    event = costs.record(
        session,
        stage=Stage.look,
        model=settings.image_model,
        reason=reason,
        input_tokens=result.input_tokens,
        units=result.units,
        unit_kind=result.unit_kind,
        cost_usd=result.cost_usd,
        free=practice,
        pipeline=pipeline,
    )
    return key, event
