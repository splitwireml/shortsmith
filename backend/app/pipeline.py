"""The video state machine: one function per stage, plus `advance`.

`advance(session, video, config)` runs the stage the video is waiting for,
saves the result, and never raises: a failing stage leaves the video
`failed` with a plain-language reason and `failed_status` set, so Retry
can resume there. Finished clips keep their `storage_key`, so a retry —
or remaking one clip the reviewer named — never pays twice (V3, V4).

Each stage returns the next status; `advance` saves the successful
transition. Paid checkpoints inside a stage (a finished clip and its
cost) are still committed at once by `costs.record`.

Publishing (`approved`) guards against a double upload (Y2): a stored
YouTube id means “already up”, and the `publishing` status is
committed before any byte is sent, so a crash mid-upload can never
silently retry — start-up turns it into a plain failure instead.
"""

import asyncio
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, col, select

from app import assets, clip_audio, costs, db, media, stitch, youtube
from app.agents import planner, reviewer
from app.config import Config
from app.models import (
    ApprovalMode,
    Asset,
    Clip,
    Pipeline,
    Settings,
    Stage,
    UnitKind,
    Video,
    VideoStatus,
)
from app.storage import Storage


def _clip_key(video_id: int, index: int) -> str:
    return f"videos/{video_id}/clip_{index}.mp4"


def clip_file_key(storage: Storage, clip: Clip) -> str | None:
    """The clip's file key when that file is on disk, else None.

    `clip.storage_key` is the remake signal; this says what file is
    actually there, so a clip flagged for a remake still has one.
    """
    key = _clip_key(clip.video_id, clip.index)
    return key if storage.exists(key) else None


def _final_key(video_id: int) -> str:
    return f"videos/{video_id}/final.mp4"


def _thumb_key(video_id: int) -> str:
    return f"videos/{video_id}/thumb.png"


def _frame_key(video_id: int, index: int, which: str) -> str:
    return f"videos/{video_id}/frame_{index}_{which}.png"


def _scene(scenes: list, index: int) -> dict:
    return (scenes[index] or {}) if index < len(scenes) else {}


def clip_frame_keys(
    storage: Storage, clip: Clip, scenes: list
) -> tuple[str | None, str | None]:
    """The clip's start and end frame keys when those files are on disk.

    A continuing scene has no start file of its own: its start frame
    is the previous scene's end file.
    """
    scene = _scene(scenes, clip.index)
    if scene.get("continues") and clip.index > 0:
        start = _frame_key(clip.video_id, clip.index - 1, "end")
    else:
        start = _frame_key(clip.video_id, clip.index, "start")
    end = _frame_key(clip.video_id, clip.index, "end")
    return (
        start if storage.exists(start) else None,
        end if storage.exists(end) else None,
    )


def _scene_assets(session: Session, scene: dict, settings: Settings) -> list[Asset]:
    """The assets a planned scene names that are still usable, in plan order.

    Deleted and no-longer-ready assets are skipped silently (the plan
    may predate a remake or the practice switch), and all of them while
    another provider makes the media (Google only, for now). `active` is
    not checked here: that toggle gates new planning, not rendering a
    video that was already planned with the asset.
    """
    if not assets.characters_allowed(settings):
        return []
    found = []
    for asset_id in scene.get("asset_ids") or []:
        asset = session.get(Asset, asset_id)
        if asset is not None and assets.is_ready(asset, settings.practice_mode):
            found.append(asset)
    return found


def _picture_bytes(storage: Storage, key: str | None, practice: bool) -> bytes | None:
    """A usable picture's bytes, or None: unusable and missing both skip."""
    usable = assets.usable_picture_key(key, practice)
    if usable is None or not storage.exists(usable):
        return None
    return storage.path(usable).read_bytes()


def _look_pictures(
    storage: Storage, recipe: Pipeline, practice: bool
) -> list[tuple[str, bytes]]:
    """The recipe's usable look pictures, places then characters, each
    with the plain label the look sentence names it by.

    None while "Videos match these pictures" is off, so every call
    stays exactly as it was before look pictures (docs/16).
    """
    if not recipe.match_look:
        return []
    found: list[tuple[str, bytes]] = []
    for label, key in (
        ("a sample place", recipe.look_setting_key),
        ("a sheet of sample characters", recipe.look_cast_key),
    ):
        data = _picture_bytes(storage, key, practice)
        if data is not None:
            found.append((label, data))
    return found


def _look_sentence(labels: list[str]) -> str:
    """The line that says what the look references are, naming only the
    pictures that were sent."""
    return (
        "Some reference pictures show this channel's look: "
        + " and ".join(labels)
        + ". Match their art style, colours and light; do not copy "
        "them and do not draw a grid."
    )


def _with_looks(
    refs: list[bytes],
    prompt: str,
    look_pictures: list[tuple[str, bytes]],
    limit: int,
) -> tuple[list[bytes], str]:
    """Refs and prompt with the look pictures that fit in `limit` places
    added and named; both unchanged when none fit, so a call without
    them stays byte for byte today's."""
    sent = look_pictures[: max(0, limit - len(refs))]
    if not sent:
        return refs, prompt
    return (
        refs + [data for _, data in sent],
        prompt + "\n\n" + _look_sentence([label for label, _ in sent]),
    )


def _thumbnail_references(
    session: Session, storage: Storage, scenes: list, settings: Settings
) -> list[bytes]:
    """Looks the plan uses, first scene first, each asset once, at most 6."""
    refs: list[bytes] = []
    seen: set[int] = set()
    for scene in scenes:
        for asset in _scene_assets(session, scene or {}, settings):
            if asset.id in seen:
                continue
            seen.add(asset.id)
            data = _picture_bytes(storage, asset.appearance_key, settings.practice_mode)
            if data is not None:
                refs.append(data)
            if len(refs) >= 6:
                return refs
    return refs


def _clip_references(
    storage: Storage, scene_assets: list[Asset], thumb_bytes: bytes, practice: bool
) -> list[tuple[str, bytes]]:
    """References for one clip: cast looks, the setting, then the thumbnail."""
    refs: list[tuple[str, bytes]] = []
    for asset in scene_assets:
        if asset.kind != "character":
            continue
        look = _picture_bytes(storage, asset.appearance_key, practice)
        if look is not None:
            refs.append((f"{asset.name} — how they look", look))
        style = _picture_bytes(storage, asset.style_key, practice)
        if style is not None:
            refs.append((f"{asset.name} — their outfit and style", style))
    for asset in scene_assets:
        if asset.kind != "environment":
            continue
        look = _picture_bytes(storage, asset.appearance_key, practice)
        if look is not None:
            refs.append((f"The setting: {asset.name}", look))
    # Omni takes at most 6; the thumbnail always keeps the last place.
    return refs[:5] + [("This video's thumbnail, for the overall look", thumb_bytes)]


def _ref_count(count: int) -> str:
    return f"{count} reference picture" + ("" if count == 1 else "s")


def _frames_to_draw(
    storage: Storage, video: Video, clips: list[Clip], scenes: list
) -> list[tuple[int, str, str, str]]:
    """Described frames not on disk yet, in clip order, start then end.

    A continuing scene draws no start: it picks up the previous end,
    which is drawn as that scene's end frame. Every other described
    frame is drawn, end frames included — one may be the next start.
    """
    todo: list[tuple[int, str, str, str]] = []
    for clip in clips:
        scene = _scene(scenes, clip.index)
        continues = bool(scene.get("continues")) and clip.index > 0
        for which in ("start", "end"):
            if which == "start" and continues:
                continue
            description = scene.get(f"{which}_frame") or ""
            key = _frame_key(video.id, clip.index, which)
            if description and not storage.exists(key):
                todo.append((clip.index, which, key, description))
    return todo


async def _draw_frames(
    session: Session,
    video: Video,
    config: Config,
    settings: Settings,
    storage: Storage,
    *,
    clip_count: int,
    plan: dict,
    style: str,
    thumb_bytes: bytes,
    todo: list[tuple[int, str, str, str]],
    look_pictures: list[tuple[str, bytes]],
) -> None:
    """Draw each missing frame and record it, in the order given."""
    for index, which, key, description in todo:
        scene = _scene(plan.get("scenes") or [], index)
        scene_assets = _scene_assets(session, scene, settings)
        # The same picker the clips use, minus its thumbnail: the look
        # pictures take the free places before it, 6 at most (docs/16).
        picked = _clip_references(
            storage, scene_assets, thumb_bytes, settings.practice_mode
        )
        refs = [data for _, data in picked[:-1]]
        prompt = f"{style}\n\n{description}" if style else description
        # With smooth scenes the clip starts from these pictures, so the
        # people who speak without a picture of their own are drawn here too.
        names = [
            f"{asset.name} ({asset.role})"
            if asset.kind == "character" and asset.role
            else asset.name
            for asset in scene_assets
        ] + clip_audio.invented_people(plan, scene)
        if names:
            prompt += f"\n\nIn this picture: {', '.join(names)}."
        refs, prompt = _with_looks(refs, prompt, look_pictures, 5)
        refs.append(thumb_bytes)
        made = await media.generate_image(
            prompt, references=refs, settings=settings, config=config
        )
        storage.put(key, made.data)
        costs.record(
            session,
            stage=Stage.frames,
            model=settings.image_model,
            reason=f"Clip {index + 1} of {clip_count} — {which} frame",
            input_tokens=made.input_tokens,
            units=made.units,
            unit_kind=made.unit_kind,
            cost_usd=made.cost_usd,
            free=settings.practice_mode,
            video=video,
        )


def _frames_for_clip(storage: Storage, clip: Clip, scenes: list) -> tuple[bytes, ...]:
    """The frame pictures this clip animates between, if it has a start.

    No start frame means no frames at all (today's reference call);
    over 10 s the video model takes the start frame only (§9).
    """
    start, end = clip_frame_keys(storage, clip, scenes)
    if start is None:
        return ()
    frames = [storage.path(start).read_bytes()]
    if end is not None and clip.seconds <= 10:
        frames.append(storage.path(end).read_bytes())
    return tuple(frames)


def _character_faces(
    storage: Storage, scene_assets: list[Asset], practice: bool
) -> list[tuple[str, bytes]]:
    """Appearance pictures for a clip made from frames: at most two
    characters, named, and nothing else — the frames carry the rest."""
    refs: list[tuple[str, bytes]] = []
    for asset in scene_assets:
        if asset.kind != "character":
            continue
        look = _picture_bytes(storage, asset.appearance_key, practice)
        if look is not None:
            refs.append((asset.name, look))
        if len(refs) >= 2:
            break
    return refs


def _clips(session: Session, video: Video) -> list[Clip]:
    return list(
        session.exec(
            select(Clip).where(Clip.video_id == video.id).order_by(col(Clip.index))
        ).all()
    )


async def _plan(session: Session, video: Video, config: Config) -> VideoStatus:
    # Reserve the whole video up front: never spend even the planner's
    # cents on a video whose clips (dollars) would not fit the caps.
    # In practice mode the media is free, so only the text call itself
    # is reserved — a small cap must not block a practice run.
    settings = db.get_settings(session)
    recipe = session.get(Pipeline, video.pipeline_id)
    if settings.practice_mode:
        upcoming = costs.TEXT_RESERVE_USD
    elif recipe is not None:
        upcoming = costs.estimate_video_usd(
            settings, recipe.target_seconds, recipe.video_resolution
        ) + costs.estimate_image_usd(settings)
    else:
        upcoming = 0.0
    costs.check_budget(session, video, upcoming_usd=upcoming)
    plan, who_speaks = await planner.plan_video(session, video, config)
    for old in _clips(session, video):
        session.delete(old)
    # The new plan must never animate the old plan's frame pictures;
    # old clip files are simply overwritten when the new clips are made.
    storage = Storage(config.media_dir)
    for key in storage.list(f"videos/{video.id}/"):
        if key.rsplit("/", 1)[-1].startswith("frame_"):
            storage.delete(key)
    video.title = plan.title
    video.plan = {**plan.model_dump(), **who_speaks}
    session.add(video)
    session.add_all(
        [
            Clip(video_id=video.id, index=i, prompt=scene.prompt, seconds=scene.seconds)
            for i, scene in enumerate(plan.scenes)
        ]
    )
    return VideoStatus.generating


async def _generate(session: Session, video: Video, config: Config) -> VideoStatus:
    # Snapshot, not the live row: commits in this pass would refresh it, so
    # a switch flipped mid-pass must wait for the next pass. A video already
    # marked practice keeps making practice media, whatever the switch says.
    current = db.get_settings(session)
    settings = current.model_copy(
        update={"practice_mode": current.practice_mode or video.practice}
    )
    recipe = session.get(Pipeline, video.pipeline_id)
    if recipe is None:
        raise RuntimeError("This video's recipe could not be found, so its clips cannot be made.")
    resolution = recipe.video_resolution
    storage = Storage(config.media_dir)
    clips = _clips(session, video)
    if not clips:
        raise RuntimeError("This video has no scenes to make yet. Press Retry to plan it again.")
    plan = video.plan or {}
    style = plan.get("style_bible") or ""
    scenes = plan.get("scenes") or []
    thumb_prompt = plan.get("thumbnail_prompt") or video.title or "Video thumbnail"
    thumb_key = _thumb_key(video.id)
    missing = [clip for clip in clips if clip.storage_key is None]
    thumb_missing = not storage.exists(thumb_key)
    # Frames are drawn only while the recipe's switch is on; clips use
    # whatever frame files are already on disk either way.
    frames_todo = (
        _frames_to_draw(storage, video, clips, scenes) if recipe.keyframes else []
    )
    upcoming = 0.0
    if not settings.practice_mode:
        upcoming = costs.estimate_video_usd(
            settings, sum(c.seconds for c in missing), resolution
        )
        pictures = (1 if thumb_missing else 0) + len(frames_todo)
        if pictures:
            upcoming += pictures * costs.estimate_image_usd(settings)
        if settings.voice_provider != "google":  # the narrator speaks each line first
            lines = [c for c in missing if _scene(scenes, c.index).get("narration")]
            upcoming += len(lines) * costs.SPEECH_RESERVE_USD
    costs.check_budget(session, video, upcoming_usd=upcoming)
    if settings.practice_mode and (missing or thumb_missing) and not video.practice:
        # This video's media is practice media from here on, whatever the
        # switch says later; saved at once so a later failure keeps it.
        video.practice = True
        session.add(video)
        session.commit()

    # The recipe's look pictures ride along on the picture calls below
    # while the switch is on (docs/16); loaded only when a picture is
    # still to be drawn, so a clip-only retry never opens them. Off,
    # or none usable, this is empty and every call stays as it was.
    look_pictures = (
        _look_pictures(storage, recipe, settings.practice_mode)
        if thumb_missing or frames_todo
        else []
    )

    # Thumbnail first: frame pictures and frame-less clip calls get it as
    # a subject reference, so the clips look like one video. It is drawn
    # from the looks the plan uses, so its cast and setting match the clips.
    if thumb_missing:
        thumb_refs = _thumbnail_references(session, storage, scenes, settings)
        thumb_refs, thumb_text = _with_looks(thumb_refs, thumb_prompt, look_pictures, 6)
        thumb = await media.generate_image(
            thumb_text, references=thumb_refs, settings=settings, config=config
        )
        storage.put(thumb_key, thumb.data)
        costs.record(
            session,
            stage=Stage.thumbnail,
            model=settings.image_model,
            reason="Thumbnail picture" + (f", {_ref_count(len(thumb_refs))}" if thumb_refs else ""),
            input_tokens=thumb.input_tokens,
            units=thumb.units,
            unit_kind=thumb.unit_kind,
            cost_usd=thumb.cost_usd,
            free=settings.practice_mode,
            video=video,
        )
    thumb_bytes = storage.path(thumb_key).read_bytes()

    # Every missing frame before the first clip, so each clip can
    # animate from its start picture to its end picture.
    if frames_todo:
        await _draw_frames(
            session, video, config, settings, storage,
            clip_count=len(clips), plan=plan, style=style,
            thumb_bytes=thumb_bytes, todo=frames_todo,
            look_pictures=look_pictures,
        )

    for clip in missing:
        # The style bible rides along on every clip for a consistent look;
        # the stored prompt stays the scene prompt alone, so a remade clip
        # can simply replace it.
        prompt = f"{style}\n\n{clip.prompt}" if style else clip.prompt
        # The planned scene (narration or lines, cast, speaker) is looked up
        # by index, not stored on the clip, so a remade clip keeps them even
        # though the reviewer replaced its visual prompt. Assets deleted
        # or no longer usable since planning are skipped silently.
        scene = _scene(scenes, clip.index)
        scene_assets = _scene_assets(session, scene, settings)
        names = [
            f"{asset.name} ({asset.role})" if asset.role else asset.name
            for asset in scene_assets
            if asset.kind == "character"
        ] + clip_audio.invented_people(plan, scene)
        if names:
            prompt += f"\n\nIn this scene: {', '.join(names)}."
        spoken, said = await clip_audio.scene_audio(
            session, video, config, settings,
            plan=plan, scene=scene, label=f"Clip {clip.index + 1} of {len(clips)}",
        )
        prompt += said
        # With a start frame on disk the clip animates between its
        # frames, and only the characters' faces ride along; without
        # one it is exactly the reference call it was before frames.
        frames = _frames_for_clip(storage, clip, scenes)
        if frames:
            references = _character_faces(storage, scene_assets, settings.practice_mode)
        else:
            references = _clip_references(
                storage, scene_assets, thumb_bytes, settings.practice_mode
            )
        reason = (
            f"Clip {clip.index + 1} of {len(clips)} — {clip.seconds} s of video, "
            f"{_ref_count(len(frames) + len(references))}"
        )
        try:
            made = await media.generate_clip(
                prompt,
                clip.seconds,
                resolution=resolution,
                settings=settings,
                config=config,
                references=references,
                frames=frames,
            )
        except media.PaidButNotDelivered as exc:
            # The clip was charged for but its file never arrived:
            # the ledger still records it (C1), then the stage fails.
            costs.record(
                session,
                stage=Stage.video,
                model=settings.video_model,
                reason=f"{reason} (paid for, but the file never arrived)",
                input_tokens=exc.input_tokens,
                units=float(clip.seconds),
                unit_kind=UnitKind.video_seconds,
                cost_usd=exc.cost_usd,
                free=settings.practice_mode,
                video=video,
                resolution=resolution,
            )
            raise
        key = _clip_key(video.id, clip.index)
        if spoken is None:
            storage.put(key, made.data)
        else:
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    clip_path, wav_path = Path(tmp) / "clip.mp4", Path(tmp) / "voice.wav"
                    out_path = Path(tmp) / "mixed.mp4"
                    clip_path.write_bytes(made.data)
                    wav_path.write_bytes(spoken.data)
                    await asyncio.to_thread(stitch.mix_voice, clip_path, wav_path, out_path)
                    storage.put(key, out_path.read_bytes())
            except (OSError, RuntimeError):
                # The clip was paid for but never landed (its key stays
                # unset, so Retry remakes it): like PaidButNotDelivered,
                # the ledger still records it before the stage fails.
                # ponytail: ffmpeg on our own files, so this is rare.
                costs.record(
                    session,
                    stage=Stage.video,
                    model=settings.video_model,
                    reason=f"{reason} (paid for, but the voice-over could not be mixed in)",
                    input_tokens=made.input_tokens,
                    units=made.units,
                    unit_kind=made.unit_kind,
                    cost_usd=made.cost_usd,
                    free=settings.practice_mode,
                    resolution=resolution,
                    video=video,
                )
                raise
        clip.storage_key = key
        session.add(clip)
        # record() commits at once, saving this clip and its cost together:
        # either both survive a later failure or neither does (V4).
        costs.record(
            session,
            stage=Stage.video,
            model=settings.video_model,
            reason=reason,
            input_tokens=made.input_tokens,
            units=made.units,
            unit_kind=made.unit_kind,
            cost_usd=made.cost_usd,
            free=settings.practice_mode,
            resolution=resolution,
            video=video,
        )

    paths = [storage.path(clip.storage_key) for clip in _clips(session, video)]
    await asyncio.to_thread(stitch.stitch, paths, storage.path(_final_key(video.id)), resolution)
    return VideoStatus.reviewing


async def _review(session: Session, video: Video, config: Config) -> VideoStatus:
    costs.check_budget(session, video, upcoming_usd=costs.TEXT_RESERVE_USD)
    storage = Storage(config.media_dir)
    final_key = _final_key(video.id)
    if not storage.exists(final_key):
        raise RuntimeError("The finished video file is missing, so it cannot be checked.")
    review = await reviewer.review_video(session, video, config, storage.path(final_key))
    video.review = review.model_dump()
    by_index = {clip.index: clip for clip in _clips(session, video)}
    bad = [item for item in review.bad_clips if item.index in by_index]
    if bad and video.review_rounds < 1:
        # Remake only the named clips, with the reviewer's better prompts,
        # at most one round (V3). Clearing the key is the remake signal.
        for item in bad:
            clip = by_index[item.index]
            clip.prompt = item.better_prompt
            clip.storage_key = None
            session.add(clip)
        video.review_rounds += 1
        return VideoStatus.generating
    recipe = session.get(Pipeline, video.pipeline_id)
    auto = (
        recipe is not None
        and recipe.approval_mode == ApprovalMode.auto
        and not video.is_test  # a test video always waits for a person (P4)
        and review.score >= recipe.auto_approve_score
    )
    return VideoStatus.approved if auto else VideoStatus.awaiting_approval


async def _publish(session: Session, video: Video, config: Config) -> VideoStatus:
    if video.youtube_id:  # already uploaded once — never again (Y2)
        video.published_at = video.published_at or datetime.now(UTC)
        return VideoStatus.published
    recipe = session.get(Pipeline, video.pipeline_id)
    if recipe is None:
        raise RuntimeError("This video's recipe could not be found, so it cannot be published.")
    storage = Storage(config.media_dir)
    final_key = _final_key(video.id)
    if not storage.exists(final_key):
        raise RuntimeError("The finished video file is missing, so it cannot be published.")
    thumb_key = _thumb_key(video.id)
    settings = db.get_settings(session)
    plan = video.plan or {}
    # The lock is committed before any byte is sent: a crash mid-upload
    # leaves `publishing` behind, which start-up recovery reports
    # instead of risking a second upload.
    video.status = VideoStatus.publishing
    session.add(video)
    session.commit()
    youtube_id = await asyncio.to_thread(
        youtube.upload,
        config,
        video_path=storage.path(final_key),
        title=video.title or plan.get("title") or "Untitled",
        description=plan.get("description") or "",
        tags=list(plan.get("tags") or []),
        privacy=recipe.visibility.value,
        practice=settings.practice_mode or video.practice,
    )
    # The id is saved the moment YouTube hands it over, before any
    # thumbnail work: a restart during processing can no longer lose
    # a video YouTube already has.
    video.youtube_id = str(youtube_id)
    video.published_at = datetime.now(UTC)
    video.status = VideoStatus.published
    session.add(video)
    session.commit()
    if storage.exists(thumb_key):
        note = await asyncio.to_thread(
            youtube.set_thumbnail, config, video.youtube_id, storage.path(thumb_key)
        )
        if note:  # published fine; the note rides along on the video page
            video.error = note
    return VideoStatus.published


INTERRUPTED_UPLOAD_MESSAGE = (
    "The upload was interrupted. Check your YouTube channel; "
    "if the video is not there, press Retry."
)


def recover_publishing(session: Session) -> None:
    """Start-up: a video left in `publishing` was cut off mid-upload.

    It becomes `failed` from `approved` (`publishing` is a lock, not a
    stage), so Retry re-enters publish — after the user has checked
    the channel, as the message says. # ponytail: we do not query
    YouTube to auto-resolve this.
    """
    stuck = session.exec(select(Video).where(Video.status == VideoStatus.publishing)).all()
    for video in stuck:
        video.status = VideoStatus.failed
        video.failed_status = VideoStatus.approved
        video.error = INTERRUPTED_UPLOAD_MESSAGE
        session.add(video)
    if stuck:
        session.commit()


def _plain_message(exc: Exception) -> str:
    lines = [line.strip() for line in str(exc).splitlines() if line.strip()]
    if not lines:
        return "Something went wrong while making this video. Press Retry to try again."
    return lines[0][:500]


def _fail(session: Session, video: Video, where: VideoStatus, message: str) -> None:
    session.rollback()
    fresh = session.get(Video, video.id)
    if fresh is None:
        return
    fresh.status = VideoStatus.failed
    fresh.failed_status = where
    fresh.error = message
    session.add(fresh)
    session.commit()


async def publish_as_is(session: Session, video: Video, config: Config) -> Video:
    """Join only the clip files on disk and approve a stopped video.

    Raises ValueError with one plain sentence when this video cannot be
    published as it is; the video is left exactly as it was.
    """
    if video.media_deleted_at is not None:
        raise ValueError(
            "The clip files were cleaned up to save space, so there is nothing to publish."
        )
    if VideoStatus(video.status) != VideoStatus.failed or video.failed_status not in (
        VideoStatus.generating,
        VideoStatus.reviewing,
    ):
        raise ValueError("Only a stopped video with finished clips can be published as it is.")
    storage = Storage(config.media_dir)
    # "As they are" means whatever file is on disk: a clip flagged for a
    # remake has its storage_key cleared, but its earlier file remains.
    paths = []
    for clip in _clips(session, video):
        key = clip_file_key(storage, clip)
        if key is not None:
            paths.append(storage.path(key))
    if not paths:
        raise ValueError("No clips have been made yet, so there is nothing to publish.")
    recipe = session.get(Pipeline, video.pipeline_id)
    if recipe is None:
        raise ValueError("This video's recipe could not be found, so it cannot be published.")
    try:
        await asyncio.to_thread(
            stitch.stitch, paths, storage.path(_final_key(video.id)), recipe.video_resolution
        )
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc
    video.status = VideoStatus.approved
    video.error = None
    video.failed_status = None
    session.add(video)
    session.commit()
    session.refresh(video)
    return video


async def advance(session: Session, video: Video, config: Config) -> Video:
    """Run the one stage this video is waiting for. Resting states do nothing."""
    stages = {
        VideoStatus.queued: _plan,
        VideoStatus.generating: _generate,
        VideoStatus.reviewing: _review,
        VideoStatus.approved: _publish,
    }
    where = VideoStatus(video.status)
    stage_fn = stages.get(where)
    if stage_fn is None:
        return video
    try:
        # Cleared before, not after: publish may leave a thumbnail note
        # in `error` on an otherwise successful run.
        video.error = None
        video.status = await stage_fn(session, video, config)
        video.failed_status = None
        session.add(video)
        session.commit()
    except asyncio.CancelledError:
        raise
    except costs.BudgetExceeded as exc:
        _fail(session, video, where, str(exc))
    except Exception as exc:  # noqa: BLE001 — the video page must always say why
        _fail(session, video, where, _plain_message(exc))
    return video
