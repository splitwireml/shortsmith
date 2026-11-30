"""The planner's brief: a recipe turned into the text the planner is shown (V2).

Pure recipe-to-text, no database and no agent: the clip timing rules (the
cost estimate uses them too) and who speaks (docs/09-who-speaks.md).
"""

from app import assets
from app.models import Asset, Lesson, Pipeline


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


# "characters" recipes (docs/09-who-speaks.md): the clip model voices every line.
_CHARACTERS_LINE = "Who speaks: the characters, like a scene from a show; no narrator"
_CHARACTERS_ASSET_RULE = (
    "Per scene, list in asset_ids the numbers shown in it (at most 2 characters and 1 "
    "setting); leave it empty when no asset fits. Assets are optional — never force them in."
)
_CHARACTERS_CLOSE = (
    "The characters speak on screen, each in their own voice, like a scene from a show. "
    "List the cast once: a character from the list above by its name and asset_id; anyone "
    "you invent with a name, a look and a voice, each a short phrase. Give each scene its "
    "lines in order: the speaker (a cast name, exactly as in the cast), how it is said (a "
    "word or two, such as \"warmly\" or \"in a whisper\") and the words. At most 3 speakers "
    "per scene, and at most 2 of the recipe's characters speak or appear in one scene. All "
    "of a scene's lines together keep to about two words per second of the scene, or they "
    "will be cut off. A scene may have no lines. Leave narration and speaker_id empty. In "
    "the thumbnail prompt, describe invented people with their cast look words."
)


def narrator(pipeline: Pipeline) -> dict:
    """The recipe's narrator as the brief names it and a "narrator" plan saves it."""
    return {
        "name": pipeline.narrator_name.strip() or "Nova",
        "voice": pipeline.narrator_voice_prompt.strip(),
    }


def _look_words(pipeline: Pipeline) -> list[str]:
    """The look words, right after the art style; none while the switch
    is off, so a legacy brief stays byte for byte today's (docs/16)."""
    if not pipeline.match_look:
        return []
    lines = []
    if pipeline.look_setting_words.strip():
        lines.append(f"Typical places: {pipeline.look_setting_words.strip()}")
    if pipeline.look_cast_words.strip():
        lines.append(f"Characters vary: {pipeline.look_cast_words.strip()}")
    return lines


def _who_speaks(pipeline: Pipeline) -> list[str]:
    """The brief's "Who speaks" line; none in legacy, so its brief stays as it was."""
    if pipeline.voice_style == "characters":
        return [_CHARACTERS_LINE]
    if pipeline.voice_style == "narrator":
        said_by = narrator(pipeline)
        voice = f" ({said_by['voice']})" if said_by["voice"] else ""
        return [f"Who speaks: a narrator, {said_by['name']}{voice}"]
    return []


def _asset_line(asset: Asset, practice_mode: bool, *, voice_marker: bool) -> str:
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
    if voice_marker and assets.has_usable_voice(asset, practice_mode):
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

    A legacy recipe with no usable assets gets byte for byte the brief
    from before characters and settings existed.
    """
    shortest, longest = clip_range(pipeline)
    clip_count = clip_count_for(pipeline)
    # Characters voice their own lines in the clip, so no speaker_id or voice marker.
    talking = pipeline.voice_style == "characters"
    lines = [
        f"Recipe: {pipeline.name}",
        f"Topic: {pipeline.niche}",
        f"Goal: {pipeline.objective}",
        f"Audience: {pipeline.audience}",
        f"Region and language notes: {pipeline.region_notes or '—'}",
        f"Genre and tone: {pipeline.genre}",
        f"Art style: {pipeline.art_style}",
        *_look_words(pipeline),
        *_who_speaks(pipeline),
        f"Target length: about {pipeline.target_seconds} seconds in total",
        f"Extra notes: {pipeline.extra_notes or '—'}",
    ]
    if offered:
        lines += ["", "Characters and settings you can use (refer to them by number):"]
        lines += [
            _asset_line(asset, practice_mode, voice_marker=not talking) for asset in offered
        ]
        lines += [
            _CHARACTERS_ASSET_RULE if talking else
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
    if talking:
        lines.append(_CHARACTERS_CLOSE)
    return "\n".join(lines)
