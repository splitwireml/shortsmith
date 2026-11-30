"""Characters and settings: making each aspect, and what counts as usable.

One naming rule tells practice work from real work (docs/05-assets.md):
practice files carry `-practice` in their key and practice voices a
`practice-voice-…` id. In real mode those count as not made and are
never sent to Google; practice mode may use either. The planner and
the generator both judge usability through the helpers here, so the
rule lives in exactly one place. Characters and settings work with
Google only for now (docs/08-providers.md): while any media comes from
another provider none is offered or sent, and nothing is deleted.
"""

from sqlmodel import Session, col, select

from app import costs, media, voice
from app.config import Config
from app.models import Asset, Pipeline, Settings, Stage, UnitKind
from app.storage import Storage


GOOGLE_ONLY = (
    "Characters and settings only work with Google for now. Switch clips, pictures and "
    "voices back to Google under AI models to make them."
)


def characters_allowed(settings: Settings) -> bool:
    """True only while clips, pictures and voices all come from Google."""
    return settings.video_provider == settings.image_provider == settings.voice_provider == "google"


def picture_key(asset_id: int, aspect: str, practice: bool) -> str:
    suffix = "-practice" if practice else ""
    return f"assets/{asset_id}/{aspect}{suffix}.png"


def voice_key(asset_id: int, practice: bool) -> str:
    suffix = "-practice" if practice else ""
    return f"assets/{asset_id}/voice{suffix}.wav"


def usable_picture_key(key: str | None, practice_mode: bool) -> str | None:
    """The key if this picture may be used in the current mode, else None."""
    if key is None:
        return None
    if not practice_mode and "-practice." in key:
        return None
    return key


def usable_voice_id(voice_id: str | None, practice_mode: bool) -> str | None:
    """The id if this voice may be used in the current mode, else None."""
    if not voice_id:
        return None
    if not practice_mode and voice_id.startswith("practice-"):
        return None
    return voice_id


def has_usable_voice(asset: Asset, practice_mode: bool) -> bool:
    return usable_voice_id(asset.voice_id, practice_mode) is not None


def is_ready(asset: Asset, practice_mode: bool) -> bool:
    """Ready means a usable appearance picture; style and voice are optional."""
    return usable_picture_key(asset.appearance_key, practice_mode) is not None


def recipe_assets(session: Session, pipeline_id: int) -> list[Asset]:
    """Every asset of a recipe, oldest first (the nested recipe config)."""
    return list(
        session.exec(
            select(Asset).where(Asset.pipeline_id == pipeline_id).order_by(col(Asset.id))
        ).all()
    )


def offered_assets(session: Session, pipeline_id: int, settings: Settings) -> list[Asset]:
    """The assets the planner may use: ready and switched on, and none at
    all while another provider makes the media."""
    if not characters_allowed(settings):
        return []
    return [
        asset
        for asset in recipe_assets(session, pipeline_id)
        if asset.active and is_ready(asset, settings.practice_mode)
    ]


def check_makeable(asset: Asset, aspect: str) -> str | None:
    """Why this aspect cannot be made yet, as one plain sentence, or None."""
    if asset.kind == "environment" and aspect != "appearance":
        return "A setting has only a look."
    prompt = getattr(asset, f"{aspect}_prompt", "") or ""
    if not prompt.strip():
        word = "look" if asset.kind == "environment" else aspect
        return f"Describe the {word} first."
    return None


def _join(*parts: str) -> str:
    return " ".join(part.strip() for part in parts if part and part.strip())


def _appearance_prompt(asset: Asset, recipe: Pipeline) -> str:
    if asset.kind == "environment":
        return _join(
            recipe.art_style,
            f"The setting: {asset.name}.",
            asset.description,
            asset.appearance_prompt,
            "No people. Vertical.",
        )
    return _join(
        recipe.art_style,
        f"Full-body picture of {asset.name}" + (f", {asset.role}." if asset.role else "."),
        asset.description,
        asset.appearance_prompt,
        "Full body, standing on a plain background, facing the camera.",
    )


def _style_prompt(asset: Asset, recipe: Pipeline, *, has_reference: bool) -> str:
    # "The same character" only makes sense with the appearance picture
    # attached; without one the role and description carry who this is.
    who = f"The same character, {asset.name}" if has_reference else asset.name
    if asset.role:
        who += f", {asset.role}"
    return _join(
        recipe.art_style,
        f"{who}.",
        asset.description,
        f"Outfit and styling: {asset.style_prompt}",
        "Full body, standing on a plain background, facing the camera.",
    )


async def make_picture(
    session: Session,
    asset: Asset,
    aspect: str,
    *,
    recipe: Pipeline,
    settings: Settings,
    config: Config,
) -> Asset:
    """Make (or remake) one picture aspect and record it at stage `assets`."""
    practice = settings.practice_mode
    upcoming = 0.0 if practice else costs.estimate_image_usd(settings)
    costs.check_budget(session, None, upcoming_usd=upcoming)
    storage = Storage(config.media_dir)
    references: list[bytes] = []
    if aspect == "style":
        # Drawn from the appearance picture so it is the same character;
        # a practice picture is never sent on a real call.
        key = usable_picture_key(asset.appearance_key, practice)
        if key is not None and storage.exists(key):
            references = [storage.path(key).read_bytes()]
    # "The same character" means the appearance picture above; the look
    # picture added next never counts as it (docs/16, decision 8).
    has_reference = bool(references)
    look_sentence = ""
    if recipe.match_look:
        # So this picture matches the look too: the characters sheet for
        # a character, the places picture for a setting, when usable.
        look_key = (
            recipe.look_cast_key if asset.kind == "character" else recipe.look_setting_key
        )
        usable = usable_picture_key(look_key, practice)
        if usable is not None and storage.exists(usable):
            references.append(storage.path(usable).read_bytes())
            look_sentence = (
                "Match the art style of the character sheet; draw only this one character."
                if asset.kind == "character"
                else "Match the art style of the sample place."
            )
    prompt = (
        _style_prompt(asset, recipe, has_reference=has_reference)
        if aspect == "style"
        else _appearance_prompt(asset, recipe)
    )
    if look_sentence:
        prompt = _join(prompt, look_sentence)
    result = await media.generate_image(
        prompt, references=references, settings=settings, config=config
    )
    key = picture_key(asset.id, aspect, practice)
    storage.put(key, result.data)
    setattr(asset, f"{aspect}_key", key)
    session.add(asset)
    reason = (
        f"Setting {asset.name} — look picture"
        if asset.kind == "environment"
        else f"Character {asset.name} — {aspect} picture"
    )
    costs.record(
        session,
        stage=Stage.assets,
        model=settings.image_model,
        reason=reason,
        input_tokens=result.input_tokens,
        units=result.units,
        unit_kind=result.unit_kind,
        cost_usd=result.cost_usd,
        free=practice,
        pipeline=recipe,
    )
    session.refresh(asset)
    return asset


async def make_voice(
    session: Session,
    asset: Asset,
    *,
    recipe: Pipeline,
    settings: Settings,
    config: Config,
) -> Asset:
    """Design (or redesign) the character's voice and record it."""
    practice = settings.practice_mode
    upcoming = 0.0 if practice else costs.TEXT_RESERVE_USD
    costs.check_budget(session, None, upcoming_usd=upcoming)
    old_id = asset.voice_id
    new_id, wav = await voice.create_voice(
        asset_id=asset.id,
        name=asset.name,
        prompt=asset.voice_prompt,
        gender=asset.voice_gender,
        language=asset.voice_language,
        settings=settings,
        config=config,
    )
    key = voice_key(asset.id, practice)
    Storage(config.media_dir).put(key, wav)
    asset.voice_id = new_id
    asset.voice_sample_key = key
    session.add(asset)
    # ponytail: whether voices.create itself is billed is UNCONFIRMED
    # (research §8); a designed voice is recorded as its sample's
    # seconds at the speech rate until a real bill says otherwise.
    costs.record(
        session,
        stage=Stage.assets,
        model=settings.voice_model,
        reason=f"Character {asset.name} — voice",
        units=voice.wav_seconds(wav),
        unit_kind=UnitKind.audio_seconds,
        free=practice,
        pipeline=recipe,
    )
    if old_id and old_id != new_id:
        try:
            await voice.delete_voice(old_id, config=config)
        except Exception:  # noqa: BLE001 — best effort; the new voice stands
            pass
    session.refresh(asset)
    return asset


async def delete_asset(session: Session, asset: Asset, *, config: Config) -> None:
    """Remove the row, its files, and its Google voice (best effort)."""
    storage = Storage(config.media_dir)
    for key in storage.list(f"assets/{asset.id}/"):
        storage.delete(key)
    voice_id = asset.voice_id
    session.delete(asset)
    session.commit()
    if voice_id:
        try:
            await voice.delete_voice(voice_id, config=config)
        except Exception:  # noqa: BLE001 — best effort; the asset is gone either way
            pass
