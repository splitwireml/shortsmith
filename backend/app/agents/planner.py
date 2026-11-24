"""Planner: recipe brief in, a full video plan out (V2).

Sees only the brief, up to 10 active lessons (the user's own first), the
last 15 titles of the same recipe, and — when the recipe has usable
characters or settings — their list. Nothing else.
"""

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from sqlalchemy import case
from sqlmodel import Session, col, select

from app import assets, db
from app.agents.base import run_agent
from app.config import Config
from app.models import Asset, Lesson, LessonSource, Pipeline, Stage, Video


class Scene(BaseModel):
    prompt: str
    seconds: int = Field(ge=3, le=15)  # one clip is 3–15 whole seconds
    narration: str = ""
    asset_ids: list[int] = Field(default_factory=list)  # characters/settings shown
    speaker_id: int | None = None  # the character who speaks the narration
    start_frame: str = ""  # the scene's first moment as one still picture
    end_frame: str = ""  # the scene's last moment as one still picture
    continues: bool = False  # starts exactly where the previous scene ended


class VideoPlan(BaseModel):
    title: str
    hook: str
    description: str
    tags: list[str]
    style_bible: str
    thumbnail_prompt: str
    scenes: list[Scene] = Field(min_length=1)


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


def clip_range(pipeline: Pipeline) -> tuple[int, int]:
    """Shortest and longest clip allowed: the recipe's clip length ± its buffer.

    Whole seconds inside the buffer, and never outside the 3-15 s the
    video model can make. With start and end frames a clip is at most
    10 s (research §9), so the whole range stops there.
    """
    base, pct = pipeline.clip_seconds, pipeline.clip_buffer_pct
    shortest = -(-base * (100 - pct) // 100)  # ceiling, in whole numbers
    longest = base * (100 + pct) // 100
    longest = min(15, longest)
    if pipeline.keyframes:
        longest = min(10, longest)
    return min(max(3, shortest), longest), longest


def clip_count_for(pipeline: Pipeline) -> int:
    """How many clips: the count whose possible total comes closest to the target.

    Ties go to the count nearest target ÷ clip length.
    """
    shortest, longest = clip_range(pipeline)
    target = pipeline.target_seconds

    def miss(n: int) -> tuple[float, float]:
        return (max(0, n * shortest - target, target - n * longest),
                abs(n - target / pipeline.clip_seconds))

    return min(range(1, target // 3 + 2), key=miss)


def _asset_line(asset: Asset, practice_mode: bool) -> str:
    if asset.kind == "environment":
        line = f"- [{asset.id}] {asset.name} — setting."
        if asset.description:
            line += f" {asset.description}"
        return line
    line = f"- [{asset.id}] {asset.name} — character."
    if asset.role:
        line += f" Role: {asset.role}."
    if asset.description:
        line += f" {asset.description}"
    if assets.has_usable_voice(asset, practice_mode):
        line += " Voice: yes"
    return line


def brief_prompt(
    pipeline: Pipeline,
    lessons: list[Lesson],
    titles: list[str],
    offered: list[Asset] | None = None,
    *,
    practice_mode: bool = True,
) -> str:
    """Everything the planner is shown, and nothing more (V2).

    With no usable assets this is byte-for-byte the brief as it was
    before characters and settings existed.
    """
    shortest, longest = clip_range(pipeline)
    clip_count = clip_count_for(pipeline)
    lines = [
        f"Recipe: {pipeline.name}",
        f"Topic: {pipeline.niche}",
        f"Goal: {pipeline.objective}",
        f"Audience: {pipeline.audience}",
        f"Region and language notes: {pipeline.region_notes or '—'}",
        f"Genre and tone: {pipeline.genre}",
        f"Art style: {pipeline.art_style}",
        f"Target length: about {pipeline.target_seconds} seconds in total",
        f"Extra notes: {pipeline.extra_notes or '—'}",
    ]
    if offered:
        lines += ["", "Characters and settings you can use (refer to them by number):"]
        lines += [_asset_line(asset, practice_mode) for asset in offered]
        lines += [
            "Per scene, list in asset_ids the numbers shown in it (at most 2 characters "
            "and 1 setting); set speaker_id to the character who speaks that scene's "
            "narration, only one marked \"Voice: yes\"; leave both empty when no asset "
            "fits. Assets are optional — never force them in."
        ]
    lines += ["", "Lessons (follow these):"]
    lines += [f"- {lesson.text}" for lesson in lessons] or ["- (none yet)"]
    lines += ["", "Recent titles for this recipe (do not repeat these):"]
    lines += [f"- {title}" for title in titles] or ["- (none yet)"]
    lines += [
        "",
        f"Use {clip_count} scenes. Each scene is one clip of about "
        f"{min(pipeline.clip_seconds, longest)} seconds: any whole number from {shortest} to "
        f"{longest}, chosen to suit the scene. Together they should come close "
        "to the target length.",
    ]
    if pipeline.keyframes:
        lines += [
            "For each scene, also describe its start frame and its end frame: the "
            "scene's first and last moment, each as one still picture (who is where, "
            "pose, framing and light — the same characters and setting as the scene). "
            "Set continues when a scene picks up exactly where the previous scene "
            "ended, with no cut; then its start_frame may be empty, because that "
            "start is the previous scene's end frame.",
        ]
    return "\n".join(lines)


async def plan_video(session: Session, video: Video, config: Config) -> VideoPlan:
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
    offered = assets.offered_assets(session, pipeline.id, settings.practice_mode)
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
    _clamp_scene_assets(plan, offered, settings.practice_mode)
    return plan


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
