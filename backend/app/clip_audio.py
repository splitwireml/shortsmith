"""What a clip is told about speech, and any voice-over spoken for it (docs/09-who-speaks.md).

Decided per scene from the saved plan, never the live recipe, so a flipped switch waits
for the next video. A scene with lines is a dialogue the clip model voices itself; a
"characters" scene without lines gets no speech at all; anything else is narration as
before (A1/A3), naming the plan's narrator when it has one. A legacy plan has no lines,
cast or narrator, so its clips are told exactly what they were told before.
"""

from sqlmodel import Session

from app import assets, costs, voice
from app.config import Config
from app.models import Asset, Settings, Stage, Video
from app.providers import MediaResult


def said_line(line: dict) -> str:
    """`Mira says warmly: "We found it."`: one rendering for clips and the reviewer."""
    how = (line.get("how") or "").strip()
    return f'{line.get("speaker")} says{" " + how if how else ""}: "{line.get("text")}"'


def _speakers(lines: list[dict]) -> list[str]:
    """Each speaker once, in order of their first line."""
    return list(dict.fromkeys(line.get("speaker") for line in lines))


def invented_people(plan: dict, scene: dict) -> list[str]:
    """Who speaks in this scene without a character picture, in order of first
    line, with their look words: `Mira (a girl in a red raincoat)`."""
    invented = {m.get("name"): m for m in plan.get("cast") or [] if m.get("asset_id") is None}
    people = []
    for speaker in _speakers(scene.get("lines") or []):
        member = invented.get(speaker)
        if member is not None:
            look = (member.get("look") or "").strip()
            people.append(f"{speaker} ({look})" if look else speaker)
    return people


async def scene_audio(
    session: Session,
    video: Video,
    config: Config,
    settings: Settings,
    *,
    plan: dict,
    scene: dict,
    label: str,
) -> tuple[MediaResult | None, str]:
    """(speech to mix over the clip, words to add to its prompt) for one planned scene."""
    lines = scene.get("lines") or []
    if lines:
        return None, "\n\n" + _dialogue(session, settings, plan, lines)
    if plan.get("voice_style") == "characters":
        # By mode, not by cast: a characters video whose planner invented
        # nobody must not fall back to a narrator either.
        return None, "\n\nNo dialogue in this scene: natural sound and music only."
    return await _narration(
        session, video, config, settings, plan=plan, scene=scene, label=label
    )


def _dialogue(session: Session, settings: Settings, plan: dict, lines: list[dict]) -> str:
    """The lines in order, then each speaker's voice words. The same words in
    every clip are what keeps a voice the same; nothing guarantees it (research §1)."""
    cast = {member.get("name"): member for member in plan.get("cast") or []}
    voices = []
    for speaker in _speakers(lines):
        words = _voice_words(session, settings, cast.get(speaker) or {})
        if words:
            voices.append(f"{speaker} — {words}.")
    block = ["Dialogue, spoken on screen, in this order:", *(said_line(line) for line in lines)]
    if voices:
        block.append("Voices: " + " ".join(voices))
    block.append("No narrator and no voice-over.")
    return "\n".join(block)


def _voice_words(session: Session, settings: Settings, member: dict) -> str:
    """A character's current voice description beats the words in the plan, so
    an edited voice is heard from the next clip on."""
    words = member.get("voice") or ""
    asset_id = member.get("asset_id")
    if asset_id is not None and assets.characters_allowed(settings):
        asset = session.get(Asset, asset_id)
        if asset is not None and asset.kind == "character" and asset.voice_prompt.strip():
            words = asset.voice_prompt
    return words.strip().removesuffix(".")  # the Voices line adds its own full stop


def _narrated(plan: dict, narration: str) -> str:
    """The plain narration line; a "narrator" plan names its narrator (the A1 shape)."""
    narrator = plan.get("narrator")
    if not narrator:
        return f'\n\nNarration: "{narration}"'
    described = f" ({narrator['voice']})" if narrator["voice"] else ""
    return f'\n\nNarration, spoken by {narrator["name"]}{described}: "{narration}"'


async def _narration(
    session: Session,
    video: Video,
    config: Config,
    settings: Settings,
    *,
    plan: dict,
    scene: dict,
    label: str,
) -> tuple[MediaResult | None, str]:
    """Who says a scene's narration: (speech to mix over the clip, words for its prompt).

    A voice-over (A3: a ready character with a usable voice; or, when
    voices come from another provider, the narrator) is spoken — and its
    cost recorded — before the clip is made, so a speech or clip failure
    never hides money already spent, and the clip is told to stay silent.
    A ready character without a usable voice keeps the A1 line, the
    clip's own audio steered by their voice description; anyone else
    gets plain narration. A planned speaker is ignored while characters
    are switched off.
    """
    narration = scene.get("narration") or ""
    if not narration:
        return None, ""
    if settings.voice_provider != "google":
        name, voice_id = "the narrator", settings.narrator_voice
    else:
        speaker_id = scene.get("speaker_id") if assets.characters_allowed(settings) else None
        candidate = session.get(Asset, speaker_id) if speaker_id is not None else None
        speaker = (
            candidate
            if candidate is not None
            and candidate.kind == "character"
            and assets.is_ready(candidate, settings.practice_mode)
            else None
        )
        if speaker is None:
            return None, _narrated(plan, narration)
        voice_id = assets.usable_voice_id(speaker.voice_id, settings.practice_mode)
        if voice_id is None:
            described = f" ({speaker.voice_prompt})" if speaker.voice_prompt else ""
            return None, f'\n\nNarration, spoken by {speaker.name}{described}: "{narration}"'
        name = speaker.name
    spoken = await voice.speak(narration, voice_id, settings=settings, config=config)
    costs.record(
        session,
        stage=Stage.voice,
        model=settings.voice_model,
        reason=f"{label} — voice-over by {name}",
        input_tokens=spoken.input_tokens,
        units=spoken.units,
        unit_kind=spoken.unit_kind,
        cost_usd=spoken.cost_usd,
        free=settings.practice_mode,
        video=video,
    )
    return spoken, "\n\nNo narration and no dialogue: natural sound and music only."
