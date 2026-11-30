"""K1: start and end frames for every clip (docs/06-keyframes.md), backend.

No network, no money: practice mode, or the paid functions replaced. Every picture the fake
`media.generate_image` returns is unique bytes, so "scene 2 starts on scene 1's end" is a real
identity check. Interfaces from the spec's "Manager decisions":
- `Pipeline.keyframes` (default on); `Scene.start_frame`, `end_frame`, `continues`.
- `media.generate_clip(..., frames=(start, end?), references=[(name label, appearance)])`.
- Frame files `videos/{id}/frame_{index}_start.png` / `_end.png`; cost stage `frames`.
- `GET /videos/{id}` clips carry `start_frame` / `end_frame` (media key or null).
- `GET /costs/estimate` takes `clip_seconds`, `clip_buffer_pct`, `keyframes`.
"""

import asyncio
import base64
import re
from types import SimpleNamespace

import pytest
from pytest import approx

from app import media, pipeline, stitch
from app.agents import brief
from app.db import get_settings
from app.models import Clip, Lesson, Pipeline, Settings, UnitKind, Video
from app.storage import Storage
from fakes import BETTER_PROMPT, GOOD_REVIEW, PLAN, fake_text_agents, flag_clip
from test_api import PIPELINE
from test_assets import PROMPT_BEFORE_ASSETS, add_asset, as_bytes, pic, set_practice
from test_engine import advance_until_rest, events_for, make_pipeline, queue_video

FRAMES = {
    "FRAME-0-START": "FRAME-0-START: two friends at the library door, wide shot, morning light.",
    "FRAME-0-END": "FRAME-0-END: the two at the first shelf, one reaching up, warm lamp light.",
    "FRAME-1-START": "FRAME-1-START: one friend alone at a reading table, close-up.",
    "FRAME-1-END": "FRAME-1-END: an open book held up to the camera, close-up.",
    "FRAME-2-END": "FRAME-2-END: a falling book caught mid-air, medium shot.",
}
PICTURES = ("appearance-practice", "style-practice")
IMAGE_PRICE = 0.0336  # gemini-nano-banana-2.1, one 1K picture (research §2)
VIDEO_1080P_PER_SECOND = 8688 * 12 / 1e6  # research §1


def smooth_plan(*cast: list[int]) -> dict:
    """PLAN with frames: scene 0 wrongly says it continues, scene 2 really does."""
    frames = [(FRAMES["FRAME-0-START"], FRAMES["FRAME-0-END"], True),
              (FRAMES["FRAME-1-START"], FRAMES["FRAME-1-END"], False),
              ("", FRAMES["FRAME-2-END"], True)]
    return {**PLAN, "scenes": [
        {**scene, "asset_ids": ids, "start_frame": start, "end_frame": end, "continues": continues}
        for scene, ids, (start, end, continues) in zip(PLAN["scenes"], cast, frames)]}


def spy_media(monkeypatch, *, paid: bool = False) -> SimpleNamespace:
    """Every picture and clip call, in order. Pictures are unique bytes; clips are real practice
    clips, or fake bytes with a fake stitch when `paid`. A prompt fragment in `fail` fails once."""
    seen = SimpleNamespace(calls=[], fail=set())
    real_clip = media.generate_clip

    async def image(prompt, **kwargs):
        data = f"PICTURE-{len(seen.calls)}".encode()
        refs = [as_bytes(r) for r in kwargs.get("references", ())]
        seen.calls.append(SimpleNamespace(kind="image", prompt=prompt, refs=refs, data=data))
        for marker in [m for m in seen.fail if m in prompt]:
            seen.fail.discard(marker)
            raise RuntimeError("The picture service did not answer in time.")
        return media.MediaResult(data=data, units=1.0, unit_kind=UnitKind.images)

    async def clip(prompt, seconds, **kwargs):
        seen.calls.append(SimpleNamespace(kind="clip", prompt=prompt, seconds=seconds,
                                          frames=list(kwargs.get("frames", ())),
                                          refs=list(kwargs.get("references", ()))))
        for marker in [m for m in seen.fail if m in prompt]:
            seen.fail.discard(marker)
            raise RuntimeError("The video service did not answer in time.")
        if paid:
            return media.MediaResult(data=b"fake-mp4", units=float(seconds),
                                     unit_kind=UnitKind.video_seconds)
        return await real_clip(prompt, seconds, **kwargs)

    monkeypatch.setattr(media, "generate_image", image)
    monkeypatch.setattr(media, "generate_clip", clip)
    if paid:
        monkeypatch.setattr(stitch, "stitch", lambda paths, out, resolution: out.write_bytes(b"final"))
    return seen


def of_kind(seen, kind: str) -> list:
    return [c for c in seen.calls if c.kind == kind]


def frame_of(prompt: str) -> str | None:
    found = re.findall(r"FRAME-\d-(?:START|END)", prompt)
    assert len(found) <= 1, f"one frame per picture call:\n{prompt}"
    return found[0] if found else None


def drawn(seen) -> dict[str, bytes]:
    """Frame marker → the bytes the picture call returned for it."""
    return {frame_of(c.prompt): c.data for c in of_kind(seen, "image") if frame_of(c.prompt)}


def frame_files(storage: Storage, prefix: str) -> list[str]:
    return [key for key in storage.list(prefix) if "/frame_" in key]


def stage_events(session, video, stage: str) -> list:
    return sorted((e for e in events_for(session, video) if e.stage == stage), key=lambda e: e.id)


def test_smooth_scenes_cap_clips_at_ten_seconds():
    # The old-database migration itself is covered in test_api.
    def recipe(on: bool, **fields) -> Pipeline:
        return Pipeline.model_validate({**PIPELINE, "keyframes": on, **fields})

    long = {"clip_seconds": 15, "clip_buffer_pct": 10, "target_seconds": 60}
    assert (brief.clip_range(recipe(True, **long)), brief.clip_count_for(recipe(True, **long))) \
        == ((10, 10), 6)
    assert (brief.clip_range(recipe(False, **long)), brief.clip_count_for(recipe(False, **long))) \
        == ((14, 15), 4)  # off: exactly today
    assert brief.clip_range(recipe(True, clip_seconds=8, clip_buffer_pct=20)) == (7, 9)  # fits already
    for seconds in range(3, 16):
        for pct in (0, 10, 20):
            shortest, longest = brief.clip_range(recipe(True, clip_seconds=seconds, clip_buffer_pct=pct))
            assert 3 <= shortest <= longest <= 10, (seconds, pct)


def test_the_planner_asks_for_frames_only_when_the_switch_is_on(session, config):
    quiet = make_pipeline(session, extra_notes="Keep it upbeat.", keyframes=False)
    session.add(Lesson(pipeline_id=quiet.id, text="Open on the punchline.", source="you"))
    session.add(Video(pipeline_id=quiet.id, status="published", title="The Moon is drifting away"))
    session.commit()
    off, on = queue_video(session, quiet), queue_video(session, make_pipeline(session, keyframes=True))

    with fake_text_agents(plan=smooth_plan([], [], [])) as calls:
        asyncio.run(pipeline.advance(session, off, config))
        asyncio.run(pipeline.advance(session, on, config))

    assert calls["planner"][0].prompt == PROMPT_BEFORE_ASSETS  # off: byte-for-byte today's
    asked = calls["planner"][1].prompt.lower()
    assert "frame" in asked and "continu" in asked
    session.refresh(off)
    session.refresh(on)
    keep = [(s["start_frame"], s["end_frame"], s["continues"]) for s in on.plan["scenes"]]
    assert keep == [(FRAMES["FRAME-0-START"], FRAMES["FRAME-0-END"], False),  # scene 0 never continues
                    (FRAMES["FRAME-1-START"], FRAMES["FRAME-1-END"], False),
                    ("", FRAMES["FRAME-2-END"], True)]
    cleared = [(s["start_frame"], s["end_frame"], s["continues"]) for s in off.plan["scenes"]]
    assert cleared == [("", "", False)] * 3


def test_frames_are_drawn_first_and_each_clip_animates_from_its_start_to_its_end(
    session, config, monkeypatch
):
    recipe = make_pipeline(session)  # practice mode; smooth scenes on by default
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=PICTURES)
    theo = add_asset(session, config, recipe, "Theo", role="sidekick", pictures=PICTURES)
    library = add_asset(session, config, recipe, "Old library", "environment",
                        pictures=("appearance-practice",))
    seen = spy_media(monkeypatch)
    video = queue_video(session, recipe)

    with fake_text_agents(plan=smooth_plan([mira.id, theo.id, library.id],
                                           [mira.id, library.id], [theo.id])):
        asyncio.run(pipeline.advance(session, video, config))  # plan
        asyncio.run(pipeline.advance(session, video, config))  # generate

    session.refresh(video)
    assert video.status == "reviewing", video.error
    storage = Storage(config.media_dir)
    made = drawn(seen)
    files = {f"videos/{video.id}/frame_{name}.png": marker for name, marker in (
        ("0_start", "FRAME-0-START"), ("0_end", "FRAME-0-END"), ("1_start", "FRAME-1-START"),
        ("1_end", "FRAME-1-END"), ("2_end", "FRAME-2-END"))}  # scene 2 continues: no start file
    assert frame_files(storage, f"videos/{video.id}/") == sorted(files)
    assert all(storage.path(key).read_bytes() == made[marker] for key, marker in files.items())

    # Thumbnail, then every frame in clip order (start then end), then the clips.
    assert [c.kind for c in seen.calls] == ["image"] * 6 + ["clip"] * 3
    assert [frame_of(c.prompt) for c in of_kind(seen, "image")] == [None, *files.values()]
    thumb = storage.path(f"videos/{video.id}/thumb.png").read_bytes()
    look = {name: pic(name, PICTURES[0]) for name in ("Mira", "Theo", "Old library")}
    style = {name: pic(name, PICTURES[1]) for name in ("Mira", "Theo")}
    scene_refs = [
        ([look["Mira"], style["Mira"], look["Theo"], style["Theo"], look["Old library"], thumb],
         ("Mira", "Theo", "Old library")),
        ([look["Mira"], style["Mira"], look["Old library"], thumb], ("Mira", "Old library")),
        ([look["Theo"], style["Theo"], thumb], ("Theo",)),
    ]
    for call in of_kind(seen, "image")[1:]:
        marker = frame_of(call.prompt)
        refs, names = scene_refs[int(marker[6])]
        assert call.refs == refs, marker  # the clips' own picker: cast, setting, thumbnail
        assert PLAN["style_bible"] in call.prompt and FRAMES[marker] in call.prompt
        assert all(name in call.prompt for name in names), call.prompt

    # Each clip: its start, its end, then only its characters' faces, each named.
    clips = of_kind(seen, "clip")
    assert [c.frames for c in clips] == [[made["FRAME-0-START"], made["FRAME-0-END"]],
                                         [made["FRAME-1-START"], made["FRAME-1-END"]],
                                         [made["FRAME-1-END"], made["FRAME-2-END"]]]
    assert [[as_bytes(r) for r in c.refs] for c in clips] == [
        [look["Mira"], look["Theo"]], [look["Mira"]], [look["Theo"]]]
    assert "Mira" in clips[0].refs[0][0] and "Theo" in clips[0].refs[1][0]

    frames = stage_events(session, video, "frames")
    image_model = get_settings(session).image_model
    assert [(e.units, e.unit_kind, e.cost_usd, e.model) for e in frames] == [
        (1, "images", 0, image_model)] * 5
    wanted = [("Clip 1 of 3", "start frame"), ("Clip 1 of 3", "end frame"),
              ("Clip 2 of 3", "start frame"), ("Clip 2 of 3", "end frame"), ("Clip 3 of 3", "end frame")]
    assert [(a in e.reason, b in e.reason) for e, (a, b) in zip(frames, wanted)] == [(True, True)] * 5


def test_a_retry_and_a_reviewer_remake_reuse_the_frames_on_disk(session, config, monkeypatch):
    seen = spy_media(monkeypatch)
    seen.fail.add("SCENE-TWO")
    recipe = make_pipeline(session)
    video = queue_video(session, recipe)

    with fake_text_agents(plan=smooth_plan([], [], []), reviews=(flag_clip(1), GOOD_REVIEW)):
        advance_until_rest(session, video, config)
        assert (video.status, video.failed_status) == ("failed", "generating")
        recipe.keyframes = False  # switched off after drawing: paid-for frames are still used
        video.status = "generating"  # what Retry does
        session.add_all([recipe, video])
        session.commit()
        advance_until_rest(session, video, config)

    assert video.status == "awaiting_approval", video.error
    assert len(of_kind(seen, "image")) == 6  # thumbnail + 5 frames, drawn once
    assert len(stage_events(session, video, "frames")) == 5
    made = drawn(seen)
    clips = of_kind(seen, "clip")  # one, two (fails), two, three, then clip 1 remade
    assert len(clips) == 5 and BETTER_PROMPT in clips[-1].prompt
    assert clips[-1].frames == clips[2].frames == [made["FRAME-1-START"], made["FRAME-1-END"]]
    storage = Storage(config.media_dir)
    assert storage.path(f"videos/{video.id}/frame_1_end.png").read_bytes() == made["FRAME-1-END"]


def test_a_failure_mid_frames_reuses_the_first_frame_on_retry(session, config, monkeypatch):
    seen = spy_media(monkeypatch)
    seen.fail.add("FRAME-0-END")  # the second picture fails, after the first has landed
    video = queue_video(session, make_pipeline(session))
    storage = Storage(config.media_dir)
    first_key = f"videos/{video.id}/frame_0_start.png"

    with fake_text_agents(plan=smooth_plan([], [], [])):
        asyncio.run(pipeline.advance(session, video, config))  # plan
        asyncio.run(pipeline.advance(session, video, config))  # generate: stops mid-frames
        session.refresh(video)
        assert (video.status, video.failed_status) == ("failed", "generating")
        first_bytes = storage.path(first_key).read_bytes()
        assert [e.reason for e in stage_events(session, video, "frames")] == [
            "Clip 1 of 3 — start frame"]
        video.status = "generating"  # what Retry does
        session.add(video)
        session.commit()
        asyncio.run(pipeline.advance(session, video, config))  # generate again

    session.refresh(video)
    assert video.status == "reviewing", video.error
    assert storage.path(first_key).read_bytes() == first_bytes  # not redrawn
    starts = [c for c in of_kind(seen, "image") if frame_of(c.prompt) == "FRAME-0-START"]
    assert len(starts) == 1 and starts[0].data == first_bytes
    assert len(stage_events(session, video, "frames")) == 5  # the first event counts once
    assert of_kind(seen, "clip")[0].frames == [first_bytes, drawn(seen)["FRAME-0-END"]]


def test_a_clip_over_ten_seconds_gets_its_start_frame_only(session, config, monkeypatch):
    recipe = make_pipeline(session, keyframes=True)
    seen = spy_media(monkeypatch)
    scenes = [{**PLAN["scenes"][0], "seconds": 12, "start_frame": FRAMES["FRAME-0-START"],
               "end_frame": FRAMES["FRAME-0-END"], "continues": False},  # planned before the cap
              {**PLAN["scenes"][1], "start_frame": "", "end_frame": FRAMES["FRAME-1-END"],
               "continues": False}]  # no start picture at all
    video = Video(pipeline_id=recipe.id, status="generating", title=PLAN["title"],
                  plan={**PLAN, "scenes": scenes})
    session.add(video)
    session.commit()
    session.add_all([Clip(video_id=video.id, index=i, prompt=s["prompt"], seconds=s["seconds"])
                     for i, s in enumerate(scenes)])
    session.commit()

    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    thumb = Storage(config.media_dir).path(f"videos/{video.id}/thumb.png").read_bytes()
    long, no_start = of_kind(seen, "clip")
    assert (long.seconds, long.frames) == (12, [drawn(seen)["FRAME-0-START"]])
    assert (no_start.frames, [as_bytes(r) for r in no_start.refs]) == ([], [thumb])  # today's call


def test_switched_off_no_frames_are_drawn_and_clip_calls_are_as_before(
    client, session, config, monkeypatch
):
    recipe = make_pipeline(session, keyframes=False)
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=PICTURES)
    seen = spy_media(monkeypatch)
    video = queue_video(session, recipe)

    with fake_text_agents(plan=smooth_plan([mira.id], [], [])):
        asyncio.run(pipeline.advance(session, video, config))
        asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    storage = Storage(config.media_dir)
    assert frame_files(storage, f"videos/{video.id}/") == []
    assert [c.kind for c in seen.calls] == ["image", "clip", "clip", "clip"]
    thumb = storage.path(f"videos/{video.id}/thumb.png").read_bytes()
    clips = of_kind(seen, "clip")
    assert [c.frames for c in clips] == [[], [], []]
    assert [as_bytes(r) for r in clips[0].refs] == [pic("Mira", PICTURES[0]), pic("Mira", PICTURES[1]),
                                                    thumb]
    assert stage_events(session, video, "frames") == []
    page = client.get(f"/api/videos/{video.id}").json()["clips"]
    assert [(c["start_frame"], c["end_frame"]) for c in page] == [(None, None)] * 3


@pytest.mark.parametrize("why", ["switched off", "practice look pictures in real mode"])
def test_without_usable_look_pictures_the_thumbnail_and_frames_are_todays(
    session, config, monkeypatch, why
):
    # docs/16: look pictures saved on the recipe, but the switch is off, or both are practice
    # pictures and this is a real video. Thumbnail and frame calls stay exactly today's.
    from uuid import uuid4

    storage = Storage(config.media_dir)
    keys = {"look_setting_key": f"looks/{uuid4().hex}-practice.png",
            "look_cast_key": f"looks/{uuid4().hex}-practice.png"}
    for key, data in zip(keys.values(), (b"LOOK-PLACES", b"LOOK-CAST")):
        storage.put(key, data)
    on = why != "switched off"
    recipe = make_pipeline(session, match_look=on, **keys)  # smooth scenes on
    assert (recipe.match_look, recipe.look_setting_key, recipe.look_cast_key) == (on, *keys.values())
    real = ("appearance", "style")  # usable in both modes
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=real)
    library = add_asset(session, config, recipe, "Old library", "environment",
                        pictures=("appearance",))
    video = queue_video(session, recipe)
    with fake_text_agents(plan=smooth_plan([mira.id, library.id], [], [library.id])):
        asyncio.run(pipeline.advance(session, video, config))  # plan
    if on:
        set_practice(session, False)
    seen = spy_media(monkeypatch, paid=True)

    asyncio.run(pipeline.advance(session, video, config))  # thumbnail, frames, clips

    session.refresh(video)
    assert video.status == "reviewing", video.error
    face, outfit = pic("Mira", "appearance"), pic("Mira", "style")
    place = pic("Old library", "appearance")
    thumb_call, *frame_calls = of_kind(seen, "image")
    assert (thumb_call.prompt, thumb_call.refs) == (PLAN["thumbnail_prompt"], [face, place])
    assert [e.reason for e in stage_events(session, video, "thumbnail")] == [
        "Thumbnail picture, 2 reference pictures"]
    thumb = storage.path(f"videos/{video.id}/thumb.png").read_bytes()
    want = {0: ([face, outfit, place, thumb], "Mira (narrator fox), Old library"),
            1: ([thumb], None), 2: ([place, thumb], "Old library")}
    assert sorted(frame_of(c.prompt) for c in frame_calls) == sorted(FRAMES)
    for call in frame_calls:
        marker = frame_of(call.prompt)
        refs, names = want[int(marker[6])]
        assert call.refs == refs, marker
        assert call.prompt == f'{PLAN["style_bible"]}\n\n{FRAMES[marker]}' + (
            f"\n\nIn this picture: {names}." if names else ""), marker


def test_planning_again_deletes_the_old_frames(session, config):
    video = queue_video(session, make_pipeline(session))
    session.add_all([Clip(video_id=video.id, index=i, prompt="old", seconds=3) for i in range(2)])
    session.commit()  # an earlier plan's clips, and their frames below
    storage = Storage(config.media_dir)
    other = f"videos/{video.id + 1}/frame_0_start.png"
    for key in (f"videos/{video.id}/frame_0_start.png", f"videos/{video.id}/frame_1_end.png", other):
        storage.put(key, b"an old picture")

    with fake_text_agents():
        asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "generating", video.error
    assert frame_files(storage, "videos/") == [other]  # only this video's frames go


def test_the_video_page_names_each_clips_start_and_end_frame(client, session):
    recipe = make_pipeline(session)
    scenes = [{**PLAN["scenes"][0], "start_frame": "a", "end_frame": "b", "continues": False},
              {**PLAN["scenes"][1], "start_frame": "", "end_frame": "c", "continues": True},
              {**PLAN["scenes"][2], "start_frame": "d", "end_frame": "", "continues": False}]
    video = Video(pipeline_id=recipe.id, status="awaiting_approval", plan={**PLAN, "scenes": scenes})
    session.add(video)
    session.commit()
    session.add_all([Clip(video_id=video.id, index=i, prompt="p", seconds=3) for i in range(3)])
    session.commit()
    storage = Storage(client.app.state.config.media_dir)
    key = {name: f"videos/{video.id}/frame_{name}.png" for name in ("0_start", "0_end", "1_end")}
    for k in key.values():
        storage.put(k, b"picture")  # scene 2's start was described but never drawn

    page = client.get(f"/api/videos/{video.id}").json()["clips"]

    assert [(c["start_frame"], c["end_frame"]) for c in page] == [
        (key["0_start"], key["0_end"]), (key["0_end"], key["1_end"]), (None, None)]


def test_a_clip_call_with_frames_sends_them_first_and_names_every_picture(config, monkeypatch):
    seen = []

    class Interactions:
        async def create(self, **kwargs):
            seen.append(kwargs)
            return SimpleNamespace(output_video=SimpleNamespace(uri="files/abc", data=None), usage=None)

    class Files:
        async def get(self, *, name):
            return SimpleNamespace(state=SimpleNamespace(name="ACTIVE"))

        async def download(self, *, file):
            return b"clip-bytes"

    async def aclose():
        pass

    class Client:
        def __init__(self, **kwargs):
            self.aio = SimpleNamespace(interactions=Interactions(), files=Files(), aclose=aclose)

    monkeypatch.setattr(media.genai, "Client", Client)
    real = Settings(practice_mode=False)
    faces = [("Mira", b"MIRA"), ("Theo", b"THEO")]

    for seconds, frames, references in ((8, (b"START", b"END"), faces), (12, (b"START",), ())):
        asyncio.run(media.generate_clip("SCENE-PROMPT", seconds, resolution="1080p", settings=real,
                                        config=config, frames=frames, references=references))

    both, start_only = ([*kwargs["input"]] for kwargs in seen)
    assert [base64.b64decode(p["data"]) for p in both[:-1]] == [b"START", b"END", b"MIRA", b"THEO"]
    words = both[-1]["text"]
    lower = words.lower()
    places = [lower.index("first frame"), lower.index("last frame"), words.index("Mira"),
              words.index("Theo"), words.index("SCENE-PROMPT")]
    assert places == sorted(places), words
    assert "reference picture" not in lower[: places[1]]  # frames are not "reference pictures"
    assert [base64.b64decode(p["data"]) for p in start_only[:-1]] == [b"START"]
    alone = start_only[-1]["text"].lower()
    assert "first frame" in alone and "last frame" not in alone and "scene-prompt" in alone


def test_the_recipe_estimate_adds_two_pictures_per_clip_when_smooth(client):
    def per_video(**params) -> float:
        answer = client.get("/api/costs/estimate", params={
            "seconds": 60, "resolution": "1080p", "clip_seconds": 15, "clip_buffer_pct": 10, **params})
        assert answer.status_code == 200, answer.text
        return answer.json()["per_video_usd"]

    today = 60 * VIDEO_1080P_PER_SECOND + IMAGE_PRICE  # the video and its thumbnail
    assert per_video() == approx(today)  # switch left out: today's answer
    assert per_video(keyframes="false") == approx(today)
    assert per_video(keyframes="true") == approx(today + 2 * 6 * IMAGE_PRICE)  # six 10 s clips


def test_frames_count_toward_the_cap_and_cost_the_picture_price(session, config, monkeypatch):
    video = queue_video(session, make_pipeline(session))
    with fake_text_agents(plan=smooth_plan([], [], [])):
        asyncio.run(pipeline.advance(session, video, config))  # planned in practice: 3 × 3 s
    planned = sum(e.cost_usd for e in events_for(session, video))  # expires the session first
    settings = get_settings(session)
    settings.practice_mode = False
    # Room for the clips and the thumbnail, not for five more pictures ($0.168).
    settings.per_video_cap_usd = planned + 9 * VIDEO_1080P_PER_SECOND + IMAGE_PRICE + 0.1
    session.add(settings)
    session.commit()
    seen = spy_media(monkeypatch, paid=True)

    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert (video.status, video.failed_status) == ("failed", "generating")
    assert "nothing was spent" in video.error and seen.calls == []

    settings.per_video_cap_usd = 6.0
    video.status = "generating"  # what Retry does
    session.add_all([settings, video])
    session.commit()
    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    assert [e.cost_usd for e in stage_events(session, video, "frames")] == approx([IMAGE_PRICE] * 5)
    assert of_kind(seen, "clip")[2].frames == [drawn(seen)["FRAME-1-END"], drawn(seen)["FRAME-2-END"]]
