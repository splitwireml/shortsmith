"""A1: characters and settings per recipe (docs/05-assets.md), without voice-over (A3).

No network, no money: practice mode, or the media / voice functions replaced.
Interface choices where the spec is silent:
- `app.assets` and `pipeline` call `media.generate_image`, `media.generate_clip`,
  `voice.create_voice` and `voice.delete_voice` through their modules, so a test can replace them.
- `voice.create_voice(...)` and `voice.delete_voice(...)` are async, like media's functions;
  `create_voice` returns `(voice_id, wav_bytes)`. Their other arguments are the coder's choice.
- `generate_image(references=...)` items may be bytes or (label, bytes); clips get (label, bytes).
- A clip's cost reason counts the thumbnail as one of its reference pictures.
- "Prompt identical to before" means everything the planner is shown (instructions + brief),
  captured below on 2026-11-24, before any A1 code existed.
"""

import asyncio
import base64
import io
import wave
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pytest import approx
from sqlmodel import select

from app import costs, media, pipeline, retention, stitch
from app.db import get_settings
from app.models import CostEvent, Lesson, Settings, UnitKind, Video
from app.storage import Storage
from conftest import call
from fakes import PLAN, fake_text_agents
from test_api import PIPELINE
from test_engine import events_for, make_pipeline, queue_video
from test_retention import make

# The planner's whole input for PIPELINE + "Keep it upbeat." + one lesson + one earlier title.
PROMPT_BEFORE_ASSETS = (
    "You plan one YouTube Short. Follow the recipe brief exactly, use the lessons, and do not "
    "repeat a recent title. Give a title, a hook for the first two seconds, a description, tags, "
    "a short style bible describing the look so every scene matches, a thumbnail prompt, and the "
    "scenes in order. Each scene is one clip with a visual prompt, its length in seconds, and the "
    "narration line if any. The narration must fit inside its clip: keep it to about two words "
    "per second of the scene (for example, at most six words in a 3-second clip), or it will be "
    "cut off mid-sentence.\n"
    "Recipe: Space facts\nTopic: astronomy\nGoal: grow subscribers\nAudience: curious teens\n"
    "Region and language notes: —\nGenre and tone: educational\nArt style: bold cartoon\n"
    "Target length: about 30 seconds in total\nExtra notes: Keep it upbeat.\n\n"
    "Lessons (follow these):\n- Open on the punchline.\n\n"
    "Recent titles for this recipe (do not repeat these):\n- The Moon is drifting away\n\n"
    "Use 10 scenes. Each scene is one clip of about 3 seconds: any whole number from 3 to 3, "
    "chosen to suit the scene. Together they should come close to the target length."
)
CHARACTER = {
    "kind": "character", "name": "Mira", "role": "narrator fox",
    "description": "Kind, curious, a little clumsy.",
    "appearance_prompt": "A small red fox in a green scarf.",
    "style_prompt": "Hand-knitted scarf, round glasses.",
    "voice_prompt": "a warm, bright young voice", "voice_gender": "female",
}
SETTING = {
    "kind": "environment", "name": "Old library",
    "description": "Dusty shelves, warm lamp light.", "appearance_prompt": "Tall oak shelves.",
}


def pic(name: str, picture: str) -> bytes:
    return f"{name}-{picture}".encode()


def add_asset(session, config, recipe, name, kind="character", *, pictures=(), **fields):
    """An asset row; each picture ("appearance", "style-practice"…) is stored as `pic()` bytes."""
    from app.models import Asset

    asset = Asset(pipeline_id=recipe.id, kind=kind, name=name, **fields)
    session.add(asset)
    session.commit()
    for picture in pictures:
        key = f"assets/{asset.id}/{picture}.png"
        Storage(config.media_dir).put(key, pic(name, picture))
        setattr(asset, f"{picture.removesuffix('-practice')}_key", key)
    session.add(asset)
    session.commit()
    session.refresh(asset)
    return asset


def plan_with(*scenes: tuple[list[int], int | None]) -> dict:
    """PLAN with (asset_ids, speaker_id) per scene."""
    return {**PLAN, "scenes": [{**s, "asset_ids": ids, "speaker_id": speaker}
                               for s, (ids, speaker) in zip(PLAN["scenes"], scenes)]}


def set_practice(session, on: bool) -> None:
    settings = get_settings(session)
    settings.practice_mode = on
    session.add(settings)
    session.commit()


def asset_events(session) -> list[CostEvent]:
    session.expire_all()
    rows = session.exec(select(CostEvent).order_by(CostEvent.id)).all()
    return [e for e in rows if e.stage == "assets"]


def as_bytes(ref) -> bytes:
    return ref if isinstance(ref, bytes) else ref[1]


def new_asset(client, pid: int, body: dict) -> int:
    made = client.post(f"/api/pipelines/{pid}/assets", json=body)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def assets_of(client, pid: int) -> dict[int, dict]:
    return {a["id"]: a for a in client.get(f"/api/pipelines/{pid}").json()["assets"]}


def two_second_wav() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\0\0" * 48000)
    return out.getvalue()


def paid_media(monkeypatch) -> SimpleNamespace:
    """Practice off: stand-ins for the paid picture and clip calls, recording what each was sent."""
    seen = SimpleNamespace(images=[], clips=[])

    async def image(prompt, **kwargs):
        seen.images.append((prompt, list(kwargs.get("references", ()))))
        return media.MediaResult(data=f"REAL-PICTURE-{len(seen.images)}".encode(), units=1.0,
                                 unit_kind=UnitKind.images, input_tokens=77)

    async def clip(prompt, seconds, **kwargs):
        seen.clips.append((prompt, kwargs["references"]))
        return media.MediaResult(data=b"fake-mp4", units=float(seconds),
                                 unit_kind=UnitKind.video_seconds, input_tokens=1234)

    monkeypatch.setattr(media, "generate_image", image)
    monkeypatch.setattr(media, "generate_clip", clip)
    monkeypatch.setattr(stitch, "stitch", lambda paths, out, resolution: out.write_bytes(b"final"))
    return seen


def test_characters_and_settings_nest_in_the_recipe(client, session, config, monkeypatch):
    from app.models import Asset

    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    made = client.post(f"/api/pipelines/{pid}/assets", json=CHARACTER)
    assert made.status_code == 201, made.text
    mira = made.json()
    assert {k: mira[k] for k in CHARACTER} == CHARACTER
    assert (mira["pipeline_id"], mira["active"], mira["voice_language"]) == (pid, True, "en-US")
    assert (mira["appearance_key"], mira["style_key"], mira["voice_id"]) == (None, None, None)
    place = client.post(f"/api/pipelines/{pid}/assets", json=SETTING).json()
    assert client.post(f"/api/pipelines/{pid}/assets", json={**SETTING, "kind": "monster"}).status_code == 422

    recipe = client.get(f"/api/pipelines/{pid}").json()
    assert recipe["name"] == PIPELINE["name"]
    assert {(a["kind"], a["name"]) for a in recipe["assets"]} == {
        ("character", "Mira"), ("environment", "Old library")}

    edit = {**CHARACTER, "name": "Mira Fox", "voice_language": "en-GB", "active": False}
    changed = client.put(f"/api/assets/{mira['id']}", json=edit)
    assert changed.status_code == 200, changed.text
    assert {k: changed.json()[k] for k in edit} == edit
    client.put(f"/api/assets/{mira['id']}", json={**edit, "kind": "environment"})
    assert assets_of(client, pid)[mira["id"]]["kind"] == "character"  # refused or ignored

    # Its files and its Google voice go with it; a voice that will not delete never fails the request.
    from app import voice

    storage = Storage(config.media_dir)
    row = session.get(Asset, mira["id"])
    row.appearance_key, row.voice_sample_key = f"assets/{row.id}/appearance.png", f"assets/{row.id}/voice.wav"
    row.voice_id = "voice_mira"
    storage.put(row.appearance_key, b"png")
    storage.put(row.voice_sample_key, b"wav")
    session.add(row)
    session.commit()
    deleted = []

    async def refuse(*args, **kwargs):
        deleted.append((*args, *kwargs.values()))
        raise RuntimeError("Google did not answer.")

    monkeypatch.setattr(voice, "delete_voice", refuse)
    assert client.delete(f"/api/assets/{mira['id']}").status_code == 204
    assert storage.list(f"assets/{mira['id']}/") == []
    assert any("voice_mira" in args for args in deleted)
    assert list(assets_of(client, pid)) == [place["id"]]

    assert client.put("/api/assets/999", json=edit).status_code == 404
    assert client.delete("/api/assets/999").status_code == 404
    assert client.post("/api/assets/999/make/appearance").status_code == 404
    assert client.post("/api/pipelines/999/assets", json=CHARACTER).status_code == 404
    client.delete(f"/api/pipelines/{pid}")
    assert client.post(f"/api/assets/{place['id']}/make/appearance").status_code == 404
    assert client.post(f"/api/pipelines/{pid}/assets", json=SETTING).status_code == 404


def test_make_a_picture_in_practice_then_for_real(client, session, config, monkeypatch):
    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    aid = new_asset(client, pid, CHARACTER)
    storage = Storage(config.media_dir)

    practice = client.post(f"/api/assets/{aid}/make/appearance")
    assert practice.status_code == 200, practice.text
    assert practice.json()["appearance_key"] == f"assets/{aid}/appearance-practice.png"
    assert storage.exists(f"assets/{aid}/appearance-practice.png")
    [free] = asset_events(session)
    assert (free.pipeline_id, free.video_id, free.cost_usd) == (pid, None, 0)
    assert "Mira" in free.reason

    set_practice(session, False)
    seen = paid_media(monkeypatch)
    # A practice picture is never sent to Google, so this style has no reference yet.
    style = client.post(f"/api/assets/{aid}/make/style")
    assert style.status_code == 200, style.text
    assert style.json()["style_key"] == f"assets/{aid}/style.png"
    assert [as_bytes(r) for r in seen.images[-1][1]] == []
    appearance = client.post(f"/api/assets/{aid}/make/appearance").json()
    assert appearance["appearance_key"] == f"assets/{aid}/appearance.png"  # the key swaps
    assert storage.path(appearance["appearance_key"]).read_bytes() == b"REAL-PICTURE-2"
    client.post(f"/api/assets/{aid}/make/style")  # again, now drawn from the real appearance
    assert [as_bytes(r) for r in seen.images[-1][1]] == [b"REAL-PICTURE-2"]
    paid = asset_events(session)[1:]
    price = costs.PRICES[get_settings(session).image_model]["per_image"]
    assert [(e.pipeline_id, e.video_id, e.cost_usd) for e in paid] == [(pid, None, approx(price))] * 3

    session.add(CostEvent(stage="video", model="gemini-omni-1.2-flash", cost_usd=31.0,
                          unit_kind="video_seconds", reason="Earlier videos"))
    session.commit()  # $31 of the default $30 monthly budget is gone
    refused = client.post(f"/api/assets/{aid}/make/appearance")
    assert refused.status_code == 409
    assert "nothing was spent" in refused.json()["detail"]
    assert (len(seen.images), len(asset_events(session))) == (3, 4)
    assert storage.path(f"assets/{aid}/appearance.png").read_bytes() == b"REAL-PICTURE-2"


# CHARACTER's appearance prompt for PIPELINE, captured before look pictures existed (docs/16).
LEGACY_APPEARANCE = (
    "bold cartoon Full-body picture of Mira, narrator fox. Kind, curious, a little clumsy. "
    "A small red fox in a green scarf. Full body, standing on a plain background, facing the camera."
)


def test_with_the_look_on_a_character_is_drawn_from_the_sheet_and_a_setting_from_the_place(
    client, session, config, monkeypatch
):
    from uuid import uuid4

    storage = Storage(config.media_dir)
    places, sheet = (f"looks/{uuid4().hex}-practice.png" for _ in range(2))
    storage.put(places, b"LOOK-PLACES")
    storage.put(sheet, b"LOOK-CAST")
    created = client.post("/api/pipelines", json={
        **PIPELINE, "match_look": False, "look_setting_key": places, "look_cast_key": sheet})
    recipe = created.json()
    assert (recipe["match_look"], recipe["look_setting_key"], recipe["look_cast_key"]) == (
        False, places, sheet)
    pid = recipe["id"]
    mira = new_asset(client, pid, CHARACTER)
    bo = new_asset(client, pid, {**CHARACTER, "name": "Bo"})
    library = new_asset(client, pid, SETTING)
    seen = []

    async def image(prompt, **kwargs):
        seen.append((prompt, [as_bytes(r) for r in kwargs.get("references", ())]))
        return media.MediaResult(data=f"PICTURE-{len(seen)}".encode(), units=1.0,
                                 unit_kind=UnitKind.images)

    monkeypatch.setattr(media, "generate_image", image)

    def make(asset_id: int, aspect: str) -> tuple[str, list[bytes]]:
        made = client.post(f"/api/assets/{asset_id}/make/{aspect}")
        assert made.status_code == 200, made.text
        return seen[-1]

    assert make(mira, "appearance") == (LEGACY_APPEARANCE, [])  # switched off: today's call
    switched = client.put(f"/api/pipelines/{pid}", json={**recipe, "match_look": True})
    assert switched.status_code == 200, switched.text

    prompt, refs = make(mira, "appearance")
    assert refs == [b"LOOK-CAST"] and "character sheet" in prompt
    prompt, refs = make(mira, "style")
    assert refs == [b"PICTURE-2", b"LOOK-CAST"]  # the appearance first, then the sheet
    assert "The same character, Mira" in prompt
    prompt, refs = make(bo, "style")  # no appearance yet: the sheet alone is not "the same"
    assert refs == [b"LOOK-CAST"] and "The same character" not in prompt
    prompt, refs = make(library, "appearance")
    assert refs == [b"LOOK-PLACES"] and "sample place" in prompt

    set_practice(session, False)  # a practice look picture is never sent for real
    assert make(mira, "appearance") == (LEGACY_APPEARANCE, [])


def test_a_setting_has_only_a_look_and_an_empty_prompt_is_refused(client, session):
    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    place = new_asset(client, pid, SETTING)
    for aspect in ("style", "voice"):
        refused = client.post(f"/api/assets/{place}/make/{aspect}")
        assert (refused.status_code, refused.json()["detail"]) == (409, "A setting has only a look.")
    mute = new_asset(client, pid, {**CHARACTER, "voice_prompt": ""})
    refused = client.post(f"/api/assets/{mute}/make/voice")
    assert (refused.status_code, refused.json()["detail"]) == (409, "Describe the voice first.")
    assert asset_events(session) == []

    look = client.post(f"/api/assets/{place}/make/appearance")
    assert look.json()["appearance_key"] == f"assets/{place}/appearance-practice.png"
    [event] = asset_events(session)
    assert "Old library" in event.reason


def test_make_voice_stores_id_and_sample_and_replaces_the_old_one(client, session, config, monkeypatch):
    from app import voice

    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    aid = new_asset(client, pid, CHARACTER)
    storage = Storage(config.media_dir)

    practice = client.post(f"/api/assets/{aid}/make/voice")
    assert practice.status_code == 200, practice.text
    body = practice.json()
    assert (body["voice_id"], body["voice_sample_key"]) == (
        f"practice-voice-{aid}", f"assets/{aid}/voice-practice.wav")
    with wave.open(str(storage.path(body["voice_sample_key"]))) as sample:
        assert sample.getnframes() / sample.getframerate() == approx(2, abs=0.3)
    assert asset_events(session)[-1].cost_usd == 0

    set_practice(session, False)
    new_ids, deleted = iter(["voice_first", "voice_second"]), []

    async def create(*args, **kwargs):
        return next(new_ids), two_second_wav()

    async def delete(*args, **kwargs):
        deleted.append((*args, *kwargs.values()))

    monkeypatch.setattr(voice, "create_voice", create)
    monkeypatch.setattr(voice, "delete_voice", delete)
    first = client.post(f"/api/assets/{aid}/make/voice")
    assert first.status_code == 200, first.text
    assert (first.json()["voice_id"], first.json()["voice_sample_key"]) == (
        "voice_first", f"assets/{aid}/voice.wav")
    assert storage.path(f"assets/{aid}/voice.wav").read_bytes() == two_second_wav()
    paid = asset_events(session)[-1]
    # 2 s of sample at the TTS audio rate: 25 tokens a second, $18 per 1M.
    assert (paid.pipeline_id, paid.video_id, paid.cost_usd) == (pid, None, approx(2 * 25 * 18 / 1e6))
    assert "Mira" in paid.reason

    assert client.post(f"/api/assets/{aid}/make/voice").json()["voice_id"] == "voice_second"
    assert any("voice_first" in args for args in deleted)
    assert not any("voice_second" in args for args in deleted)


@pytest.mark.parametrize("assets", ["none", "unusable"])
def test_planner_prompt_is_unchanged_without_usable_assets(session, config, assets):
    recipe = make_pipeline(session, extra_notes="Keep it upbeat.", keyframes=False)
    session.add(Lesson(pipeline_id=recipe.id, text="Open on the punchline.", source="you"))
    session.add(Video(pipeline_id=recipe.id, status="published", title="The Moon is drifting away"))
    session.commit()
    set_practice(session, False)  # so a practice-only picture does not count as made
    if assets == "unusable":
        add_asset(session, config, recipe, "Switched off", pictures=("appearance",), active=False)
        add_asset(session, config, recipe, "Not made yet")
        add_asset(session, config, recipe, "Practice only", pictures=("appearance-practice",))
    video = queue_video(session, recipe)

    with fake_text_agents() as calls:
        asyncio.run(pipeline.advance(session, video, config))

    assert calls["planner"][0].prompt == PROMPT_BEFORE_ASSETS


def test_planner_lists_usable_assets_and_clamps_its_answer(session, config):
    from app.agents.planner import Scene

    assert (Scene(prompt="p", seconds=3).asset_ids, Scene(prompt="p", seconds=3).speaker_id) == ([], None)
    recipe = make_pipeline(session)
    set_practice(session, False)
    made = {"pictures": ("appearance",)}
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox",
                     description="Kind, curious.", voice_id="voice_mira", **made)
    bo = add_asset(session, config, recipe, "Bo", role="sidekick", **made)
    cy = add_asset(session, config, recipe, "Cy", **made)
    pia = add_asset(session, config, recipe, "Pia", voice_id="practice-voice-9", **made)
    zed = add_asset(session, config, recipe, "Zed", active=False, **made)
    library = add_asset(session, config, recipe, "Old library", "environment",
                        description="Dusty shelves, warm lamp light.", **made)
    park = add_asset(session, config, recipe, "Park", "environment", **made)
    video = queue_video(session, recipe)
    answer = plan_with(
        ([999, zed.id, bo.id, mira.id, cy.id, park.id, library.id], bo.id),  # unknown, unoffered, too many
        ([mira.id, library.id], mira.id),
        ([pia.id], pia.id),  # a practice voice is not usable for real
    )

    with fake_text_agents(plan=answer) as calls:
        asyncio.run(pipeline.advance(session, video, config))

    prompt = calls["planner"][0].prompt
    assert prompt.index("Characters and settings you can use") > prompt.index("Extra notes:")

    def listed(asset) -> str:
        lines = [line for line in prompt.splitlines() if f"[{asset.id}] {asset.name}" in line]
        assert len(lines) == 1, f"{asset.name} should be listed once:\n{prompt}"
        return lines[0]

    assert all(s in listed(mira) for s in ("character", "Role: narrator fox", "Kind, curious.", "Voice: yes"))
    assert all("Voice: yes" not in listed(a) for a in (bo, cy, pia))
    assert all(s in listed(library) for s in ("setting", "Dusty shelves, warm lamp light."))
    listed(park)
    assert "Zed" not in prompt
    session.refresh(video)
    scenes = video.plan["scenes"]
    assert sorted(scenes[0]["asset_ids"]) == sorted([bo.id, mira.id, park.id])
    assert [s["asset_ids"] for s in scenes[1:]] == [[mira.id, library.id], [pia.id]]
    assert [s["speaker_id"] for s in scenes] == [None, mira.id, None]


def test_clips_get_cast_setting_and_thumbnail_references_in_order(session, config, monkeypatch):
    recipe = make_pipeline(session)  # practice mode: practice pictures and voices count
    both = ("appearance-practice", "style-practice")
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=both,
                     voice_prompt="a warm, bright young voice", voice_id="practice-voice-1")
    bo = add_asset(session, config, recipe, "Bo", role="sidekick", pictures=both)
    library = add_asset(session, config, recipe, "Old library", "environment",
                        pictures=("appearance-practice",))
    seen = SimpleNamespace(images=[], clips=[])
    real_image, real_clip = media.generate_image, media.generate_clip

    async def image(prompt, **kwargs):
        seen.images.append(list(kwargs.get("references", ())))
        return await real_image(prompt, **kwargs)

    async def clip(prompt, seconds, **kwargs):
        seen.clips.append((prompt, kwargs["references"]))
        return await real_clip(prompt, seconds, **kwargs)

    monkeypatch.setattr(media, "generate_image", image)
    monkeypatch.setattr(media, "generate_clip", clip)
    video = queue_video(session, recipe)
    answer = plan_with(([mira.id, bo.id, library.id], mira.id), ([], None), ([library.id], None))

    with fake_text_agents(plan=answer):
        asyncio.run(pipeline.advance(session, video, config))  # plan
        asyncio.run(pipeline.advance(session, video, config))  # generate

    session.refresh(video)
    assert video.status == "reviewing", video.error
    thumb = Storage(config.media_dir).path(f"videos/{video.id}/thumb.png").read_bytes()
    [(first_prompt, first), (second_prompt, second), (_, third)] = seen.clips
    looks = [pic("Mira", both[0]), pic("Bo", both[0]), pic("Old library", "appearance-practice")]
    assert [as_bytes(r) for r in first] == [looks[0], pic("Mira", both[1]), looks[1],
                                            pic("Bo", both[1]), looks[2], thumb]  # 6: the most
    labels = [label for label, _ in first]
    assert all(isinstance(label, str) and label for label in labels)
    assert ("Mira" in labels[0], "Bo" in labels[2], "Old library" in labels[4]) == (True, True, True)
    assert all(s in first_prompt for s in ("In this scene:", "Mira (narrator fox)", "Bo (sidekick)"))
    narration = [s["narration"] for s in PLAN["scenes"]]
    # Since A3, a voiced speaker is a voice-over: no narration line for Omni.
    assert "Narration" not in first_prompt and narration[0] not in first_prompt
    assert first_prompt.rstrip().endswith(
        "No narration and no dialogue: natural sound and music only.")
    # A scene without assets is exactly today's call: the thumbnail and the same prompt.
    assert [as_bytes(r) for r in second] == [thumb]
    assert second_prompt == f'{PLAN["style_bible"]}\n\n{PLAN["scenes"][1]["prompt"]}\n\nNarration: "{narration[1]}"'
    assert [as_bytes(r) for r in third] == [looks[2], thumb]
    # The thumbnail is drawn from the looks the plan uses, first scene first.
    assert [[as_bytes(r) for r in refs] for refs in seen.images] == [looks]
    assert all(e.input_tokens == 0 for e in events_for(session, video) if e.stage == "video")


def test_real_clips_skip_practice_and_deleted_assets_and_record_input_tokens(session, config, monkeypatch):
    recipe = make_pipeline(session)
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox",
                     pictures=("appearance", "style-practice"))
    gone = add_asset(session, config, recipe, "Gone", pictures=("appearance",))
    library = add_asset(session, config, recipe, "Old library", "environment",
                        pictures=("appearance-practice",))
    video = queue_video(session, recipe)
    with fake_text_agents(plan=plan_with(([mira.id, gone.id, library.id], None), ([], None), ([], None))):
        asyncio.run(pipeline.advance(session, video, config))  # planned in practice: all three offered
    session.delete(gone)
    session.commit()
    set_practice(session, False)
    seen = paid_media(monkeypatch)

    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    thumb, mira_look = b"REAL-PICTURE-1", pic("Mira", "appearance")
    assert [[as_bytes(r) for r in refs] for _, refs in seen.clips] == [[mira_look, thumb], [thumb], [thumb]]
    assert [[as_bytes(r) for r in refs] for _, refs in seen.images] == [[mira_look]]
    events = events_for(session, video)
    settings = get_settings(session)
    first = next(e for e in events if e.stage == "video" and e.reason.startswith("Clip 1 "))
    assert first.input_tokens == 1234
    assert "2 reference pictures" in first.reason
    input_usd = 1234 * costs.PRICES[settings.video_model]["input_per_1m"] / 1e6
    assert first.cost_usd == approx(costs.estimate_video_usd(settings, 3, "1080p") + input_usd)
    assert [e.input_tokens for e in events if e.stage == "thumbnail"] == [77]


def test_a_clip_call_sends_its_pictures_first_then_names_each_one(config, monkeypatch):
    seen, png = {}, b"\x89PNG\r\n\x1a\n-picture"

    class Interactions:
        async def create(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(
                output_video=SimpleNamespace(uri="files/abc", data=None),
                output_image=SimpleNamespace(data=base64.b64encode(png).decode(), uri=None),
                usage=SimpleNamespace(total_input_tokens=4321),
            )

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
    refs = [("Mira — how she looks", b"MIRA"), ("The setting: Old library", b"LIBRARY"),
            ("This video's thumbnail, for the overall look", b"THUMB")]

    out = asyncio.run(media.generate_clip("SCENE-PROMPT", 3, resolution="1080p", settings=real,
                                          config=config, references=refs))

    *pictures, text = seen["input"]
    assert [(p["type"], base64.b64decode(p["data"])) for p in pictures] == [
        ("image", b"MIRA"), ("image", b"LIBRARY"), ("image", b"THUMB")]
    words = text["text"]
    order = [words.index(s) for s in ("Reference pictures, in order", "1. Mira — how she looks",
                                      "2. The setting: Old library", "3. This video's thumbnail",
                                      "SCENE-PROMPT")]
    assert order == sorted(order)
    assert out.input_tokens == 4321
    picture = asyncio.run(media.generate_image("A red fox.", settings=real, config=config))
    assert (picture.data, picture.input_tokens) == (png, 4321)


def test_retention_never_touches_character_and_setting_files(session, config):
    settings = get_settings(session)
    settings.max_storage_gb = 1000 / 1e9  # far over the cap, so the size pass runs too
    session.add(settings)
    session.commit()
    storage = Storage(config.media_dir)
    old = make(session, storage, "rejected", 30)  # goes by age
    young = make(session, storage, "published", 1, published_days_ago=1)  # goes by size
    kept = ["assets/1/appearance.png", "assets/1/style-practice.png", "assets/1/voice.wav"]
    looks = [f"looks/{'a' * 32}.png", f"looks/{'b' * 32}-practice.png"]  # docs/16: kept too
    for key in kept + looks:
        storage.put(key, b"x" * 2000)

    call(retention.clean, session, config, now=datetime.now(UTC))

    assert (storage.list(f"videos/{old.id}/"), storage.list(f"videos/{young.id}/")) == ([], [])
    assert storage.list("assets/") == kept
    assert storage.list("looks/") == looks
