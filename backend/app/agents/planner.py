"""Planner: recipe brief in, a full video plan out (V2).

Sees only the brief (brief.py), up to 10 active lessons (the user's own
first), the last 15 titles of the same recipe, and — when the recipe has
usable characters or settings — their list. Nothing else.
"""

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from sqlalchemy import case
from sqlmodel import Session, col, select

from app import assets, db
from app.agents.base import run_agent
from app.agents.brief import brief_prompt, clip_range, narrator
from app.config import Config
from app.models import Asset, Lesson, LessonSource, Pipeline, Stage, Video


class CastMember(BaseModel):
    name: str
    voice: str = ""  # how they sound, repeated word for word in every clip
    look: str = ""  # invented people only; offered characters have pictures
    asset_id: int | None = None  # an offered character, when this is one of them


class Line(BaseModel):
    speaker: str  # a cast name
    how: str = ""  # how it is said: "warmly", "in a whisper"
    text: str


class Scene(BaseModel):
    prompt: str
    seconds: int = Field(ge=3, le=15)  # one clip is 3–15 whole seconds
    narration: str = ""
    asset_ids: list[int] = Field(default_factory=list)  # characters/settings shown
    speaker_id: int | None = None  # the character who speaks the narration
    start_frame: str = ""  # the scene's first moment as one still picture
    end_frame: str = ""  # the scene's last moment as one still picture
    continues: bool = False  # starts exactly where the previous scene ended
    lines: list[Line] = Field(default_factory=list)  # dialogue, "characters" recipes only


class VideoPlan(BaseModel):
    title: str
    hook: str
    description: str
    tags: list[str]
    style_bible: str
    thumbnail_prompt: str
    scenes: list[Scene] = Field(min_length=1)
    cast: list[CastMember] = Field(default_factory=list)  # "characters" recipes only


agent: Agent[None, VideoPlan] = Agent(
    output_type=VideoPlan,
    instructions=(
        "You plan one YouTube Short. Follow the recipe brief exactly, use the "
        "lessons, and do not repeat a recent title. Give a title, a hook for "
        "the first two seconds, a description, tags, a short style bible "
        "describing the look so every scene matches, a thumbnail prompt, and "
        "the scenes in order. Each scene is one clip with a visual prompt, "
        "its length in seconds, and the narration line if any. The narration "
        "must fit inside its clip: keep it to about two words per second of "
        "the scene (for example, at most six words in a 3-second clip), or "
        "it will be cut off mid-sentence."
    ),
)


async def plan_video(session: Session, video: Video, config: Config) -> tuple[VideoPlan, dict]:
    """The plan, and who speaks in it for the saved plan: `voice_style`, plus
    `narrator` in "narrator" mode. Both come from this plan's recipe snapshot,
    so a later recipe edit or a flipped switch waits for the next video."""
    pipeline = session.get(Pipeline, video.pipeline_id)
    if pipeline is None:
        raise RuntimeError("This video's recipe could not be found, so it cannot be planned.")
    pipeline = pipeline.model_copy()  # snapshot: a mid-plan recipe edit waits for the next plan
    # The user's own lessons first, newest first inside each group.
    lessons = list(
        session.exec(
            select(Lesson)
            .where(Lesson.pipeline_id == pipeline.id, col(Lesson.active).is_(True))
            .order_by(
                case((Lesson.source == LessonSource.you, 0), else_=1),
                col(Lesson.created_at).desc(),
                col(Lesson.id).desc(),
            )
            .limit(10)
        ).all()
    )
    titles = list(
        session.exec(
            select(Video.title)
            .where(Video.pipeline_id == pipeline.id, Video.id != video.id, Video.title != "")
            .order_by(col(Video.created_at).desc(), col(Video.id).desc())
            .limit(15)
        ).all()
    )
    settings = db.get_settings(session)
    offered = assets.offered_assets(session, pipeline.id, settings)
    plan = await run_agent(
        agent,
        brief_prompt(pipeline, lessons, titles, offered, practice_mode=settings.practice_mode),
        stage=Stage.planning,
        session=session,
        config=config,
        reason="Planned the video",
        video=video,
    )
    # The prompt asks for this range; the clamp guarantees it. The scene
    # count stays a request: dropping or inventing scenes would break the story.
    shortest, longest = clip_range(pipeline)
    for scene in plan.scenes:
        scene.seconds = min(max(scene.seconds, shortest), longest)
    _clamp_scene_frames(plan, pipeline)
    if pipeline.voice_style == "characters":
        _clamp_dialogue(plan, offered)
    else:  # a narrator or legacy: no cast and no lines, as before
        plan.cast = []
        for scene in plan.scenes:
            scene.lines = []
    _clamp_scene_assets(plan, offered, settings.practice_mode)
    voice: dict = {"voice_style": pipeline.voice_style}
    if pipeline.voice_style == "narrator":
        voice["narrator"] = narrator(pipeline)
    return plan, voice


def _clamp_scene_frames(plan: VideoPlan, pipeline: Pipeline) -> None:
    """Frames only exist when the recipe asks for them, and a scene can
    only continue from a previous end frame that was described."""
    if not pipeline.keyframes:
        for scene in plan.scenes:
            scene.start_frame = ""
            scene.end_frame = ""
            scene.continues = False
        return
    for index, scene in enumerate(plan.scenes):
        if index == 0 or (scene.continues and not plan.scenes[index - 1].end_frame):
            scene.continues = False


def _clamp_dialogue(plan: VideoPlan, offered: list[Asset]) -> None:
    """A "characters" plan: the clip model voices every line, so nothing is narrated.

    A cast member is an offered character only by a real id, and then by that
    character's exact name, so cast, lines and the clip's "In this scene" agree.
    Offered characters who speak in a scene go first in its asset_ids, so their
    face rides along inside the cap applied next; one who still does not fit
    keeps their lines. Lines are never dropped.
    """
    characters = {asset.id: asset for asset in offered if asset.kind == "character"}
    renamed: dict[str, str] = {}
    for member in plan.cast:
        asset = characters.get(member.asset_id)
        if asset is None:
            member.asset_id = None
        else:
            renamed[member.name] = asset.name
            member.name = asset.name
    ids = {member.name: member.asset_id for member in plan.cast if member.asset_id is not None}
    for scene in plan.scenes:
        scene.narration = ""
        scene.speaker_id = None
        for line in scene.lines:
            line.speaker = renamed.get(line.speaker, line.speaker)
        speaking = [ids[line.speaker] for line in scene.lines if line.speaker in ids]
        scene.asset_ids = speaking + scene.asset_ids  # duplicates go in the cap below


def _clamp_scene_assets(plan: VideoPlan, offered: list[Asset], practice_mode: bool) -> None:
    """Keep only what was offered and what one clip call can show.

    Unknown or unoffered ids go, then the Omni reference limit: the
    first 2 characters and the first setting per scene. A speaker
    survives only as an offered character with a usable voice.
    """
    by_id = {asset.id: asset for asset in offered}
    for scene in plan.scenes:
        kept: list[int] = []
        characters = places = 0
        for asset_id in scene.asset_ids:
            asset = by_id.get(asset_id)
            if asset is None or asset_id in kept:
                continue
            if asset.kind == "character":
                if characters >= 2:
                    continue
                characters += 1
            else:
                if places >= 1:
                    continue
                places += 1
            kept.append(asset_id)
        scene.asset_ids = kept
        speaker = by_id.get(scene.speaker_id) if scene.speaker_id is not None else None
        if (
            speaker is None
            or speaker.kind != "character"
            or not assets.has_usable_voice(speaker, practice_mode)
        ):
            scene.speaker_id = None
