"""L1: look pictures — a sample place and a sheet of sample characters per recipe
(docs/16-look-pictures.md; its "Manager decisions" win where they differ).

No network, no money: practice mode, or `media.generate_image` replaced.
Interfaces from the contract:
- POST /api/looks {kind, art_style, words, change, from_key, pipeline_id} → 201 {key, cost_usd};
  GET /api/looks/price → {usd, model, name, practice}.
- Recipe fields `match_look`, `look_setting_words`, `look_cast_words`, `look_setting_key`,
  `look_cast_key`; keys look like `looks/<32 hex>[-practice].png`.
- Cost stage `look`, reasons "Look picture — places" / "Look picture — characters", plus
  ", changed" for a carry-forward.
- The look sentence is the last paragraph of the thumbnail and frame prompts and holds
  "this channel's look". Its wording is the builder's, so these tests read it, not spell it.
New app names are never imported here, so the rest of the suite still runs before they exist.
"""

import asyncio
import re
from uuid import uuid4

from pytest import approx
from sqlmodel import select

from app import costs, media, pipeline
from app.agents import helper
from app.db import get_settings
from app.models import CostEvent, UnitKind
from app.storage import Storage
from fakes import PLAN, fake_model, fake_text_agents
from test_api import PIPELINE
from test_assets import add_asset, as_bytes, pic, set_practice
from test_engine import events_for, make_pipeline, queue_video
from test_keyframes import FRAMES, frame_of, of_kind, smooth_plan, spy_media

LOOK_PHRASE = "this channel's look"
NOT_FOUND = "That picture could not be found. Make a new one."
PRACTICE_FROM_KEY = "That is a practice picture. Make a new one with practice mode off."
BAD_RECIPE_KEY = "That look picture could not be found. Make a new one."
NO_RECIPE = "That recipe could not be found. It may have been deleted."
PRACTICE_KEY = re.compile(r"looks/[0-9a-f]{32}-practice\.png")
REAL_KEY = re.compile(r"looks/[0-9a-f]{32}\.png")
STYLE = PLAN["style_bible"]
IMAGE_PRICE = costs.PRICES["gemini-nano-banana-2.1"]["per_image"]
LOOK_FIELDS = ("match_look", "look_setting_words", "look_cast_words", "look_setting_key",
               "look_cast_key")


def put_look(config, data: bytes | None, *, practice: bool = True) -> str:
    """A look picture key; its file is stored unless `data` is None."""
    key = f"looks/{uuid4().hex}{'-practice' if practice else ''}.png"
    if data is not None:
        Storage(config.media_dir).put(key, data)
    return key


def make(client, **body):
    return client.post("/api/looks", json={"kind": "setting", "art_style": "Soft watercolour",
                                           **body})


def look_events(session) -> list[CostEvent]:
    session.expire_all()
    rows = session.exec(select(CostEvent).order_by(CostEvent.id)).all()
    return [e for e in rows if e.stage == "look"]


def paid_pictures(monkeypatch) -> list[tuple[str, list[bytes]]]:
    """Practice off: each picture call's prompt and reference bytes; answers are unique bytes."""
    seen = []

    async def image(prompt, **kwargs):
        seen.append((prompt, [as_bytes(r) for r in kwargs.get("references", ())]))
        return media.MediaResult(data=f"REAL-LOOK-{len(seen)}".encode(), units=1.0,
                                 unit_kind=UnitKind.images)

    monkeypatch.setattr(media, "generate_image", image)
    return seen


def last_paragraph(prompt: str) -> str:
    return prompt.rsplit("\n\n", 1)[-1]


def test_a_practice_make_stores_a_new_file_and_records_a_free_look_event(client, session, config):
    storage = Storage(config.media_dir)
    first = make(client, words="cosy forests")  # the new-recipe form: no recipe yet
    assert first.status_code == 201, first.text
    key = first.json()["key"]
    assert PRACTICE_KEY.fullmatch(key) and storage.exists(key)
    assert first.json()["cost_usd"] == 0

    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    cast = make(client, kind="cast", words="different ages", pipeline_id=pid)
    changed = make(client, change="at night", from_key=key, pipeline_id=pid)
    assert (cast.status_code, changed.status_code) == (201, 201), (cast.text, changed.text)
    keys = [key, cast.json()["key"], changed.json()["key"]]
    # Every make is a new file, so the earlier versions are still there to go back to.
    assert len(set(keys)) == 3 and all(PRACTICE_KEY.fullmatch(k) and storage.exists(k) for k in keys)
    model = get_settings(session).image_model
    assert [(e.pipeline_id, e.video_id, e.cost_usd, e.model, e.units, e.unit_kind, e.reason)
            for e in look_events(session)] == [
        (None, None, 0, model, 1, "images", "Look picture — places"),
        (pid, None, 0, model, 1, "images", "Look picture — characters"),
        (pid, None, 0, model, 1, "images", "Look picture — places, changed"),
    ]


def test_real_makes_are_priced_and_a_change_is_drawn_from_the_picture_it_changes(
    client, session, config, monkeypatch
):
    set_practice(session, False)
    seen = paid_pictures(monkeypatch)
    storage = Storage(config.media_dir)

    places = make(client, words="cosy forests, small villages")
    assert places.status_code == 201, places.text
    key = places.json()["key"]
    assert REAL_KEY.fullmatch(key) and storage.path(key).read_bytes() == b"REAL-LOOK-1"
    prompt, refs = seen[0]
    assert refs == []
    assert "Soft watercolour" in prompt and "cosy forests, small villages" in prompt
    assert "no people" in prompt.lower()

    cast = make(client, kind="cast", words="different ages, a few animals")
    assert cast.status_code == 201, cast.text
    prompt, refs = seen[1]
    assert refs == []
    assert "Soft watercolour" in prompt and "different ages, a few animals" in prompt
    assert "six" in prompt.lower()  # one sheet of six example characters

    changed = make(client, change="warmer light", from_key=key)
    assert changed.status_code == 201, changed.text
    prompt, refs = seen[2]
    assert refs == [b"REAL-LOOK-1"]  # exactly the picture being changed, as its one reference
    assert "warmer light" in prompt and "Soft watercolour" in prompt
    new_key = changed.json()["key"]
    assert REAL_KEY.fullmatch(new_key) and new_key != key
    assert storage.path(new_key).read_bytes() == b"REAL-LOOK-3"
    assert storage.path(key).read_bytes() == b"REAL-LOOK-1"  # the old version is kept

    events = look_events(session)
    assert [(e.pipeline_id, e.cost_usd, e.reason) for e in events] == [
        (None, approx(IMAGE_PRICE), "Look picture — places"),
        (None, approx(IMAGE_PRICE), "Look picture — characters"),
        (None, approx(IMAGE_PRICE), "Look picture — places, changed"),
    ]
    assert [a.json()["cost_usd"] for a in (places, cast, changed)] == [
        approx(e.cost_usd) for e in events]


def test_every_refusal_is_one_plain_sentence_and_spends_nothing(client, session, config, monkeypatch):
    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    gone = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    client.delete(f"/api/pipelines/{gone}")
    real = put_look(config, b"OLD-REAL", practice=False)
    practice = put_look(config, b"OLD-PRACTICE")
    missing = put_look(config, None, practice=False)
    storage = Storage(config.media_dir)
    before = storage.list("looks/")
    set_practice(session, False)
    seen = paid_pictures(monkeypatch)

    def refused(status: int, **body) -> str:
        answer = make(client, **body)
        assert answer.status_code == status, (body, answer.text)
        return answer.json()["detail"]

    # Checked in the contract's order, so each case fails only at the check it names.
    assert refused(404, art_style="", pipeline_id=999) == NO_RECIPE
    assert refused(404, pipeline_id=gone) == NO_RECIPE
    first = "Describe how the videos should look first."
    assert refused(409, art_style="   ", pipeline_id=pid) == first
    assert refused(409, change="warmer light") == NOT_FOUND  # a change needs a picture
    assert refused(409, from_key="../x.png", change="  ") == "Say what to change first."
    # An empty key is still a given key, never quietly a new picture.
    assert refused(409, from_key="") == "Say what to change first."
    for bad in ("", "../x.png", "assets/1/appearance.png", "looks/NOT-HEX.png",
                f"looks/{uuid4().hex}.jpg", f"looks/{uuid4().hex}.png/../../x.png"):
        assert refused(409, from_key=bad, change="warmer light") == NOT_FOUND, bad
    assert refused(409, from_key=practice, change="warmer light") == PRACTICE_FROM_KEY
    assert refused(409, from_key=missing, change="warmer light") == NOT_FOUND
    assert refused(422, kind="villain")
    assert seen == []

    async def refuses(prompt, **kwargs):
        raise RuntimeError("The picture service refused this prompt.\nRequest 123.")

    monkeypatch.setattr(media, "generate_image", refuses)
    assert refused(409, words="cosy forests") == "The picture service refused this prompt."

    settings = get_settings(session)  # a model with no per-picture price cannot be estimated
    settings.image_provider, settings.image_model = "openrouter", "acme/unpriced-pictures"
    session.add(settings)
    session.commit()
    assert "acme/unpriced-pictures" in refused(409, from_key=real, change="warmer light")
    settings.image_provider, settings.image_model = "google", "gemini-nano-banana-2.1"
    session.add(settings)
    session.add(CostEvent(stage="video", model="gemini-omni-1.2-flash", cost_usd=31.0,
                          unit_kind="video_seconds", reason="Earlier videos"))
    session.commit()  # $31 of the default $30 monthly budget is gone
    seen = paid_pictures(monkeypatch)
    assert "nothing was spent" in refused(409, from_key=real, change="warmer light")
    assert seen == []

    assert storage.list("looks/") == before  # nothing stored
    assert look_events(session) == []  # nothing recorded


def test_a_picture_paid_for_but_never_delivered_is_still_recorded(
    client, session, config, monkeypatch
):
    storage = Storage(config.media_dir)
    set_practice(session, False)
    pid = client.post("/api/pipelines", json=PIPELINE).json()["id"]
    before = storage.list("looks/")

    async def lost(prompt, **kwargs):
        raise media.PaidButNotDelivered(
            "Sunra finished, but the file could not be fetched. Press Retry to try again.",
            input_tokens=120, cost_usd=0.05)

    monkeypatch.setattr(media, "generate_image", lost)
    answer = make(client, words="cosy forests", pipeline_id=pid)
    assert answer.status_code == 409, answer.text
    assert answer.json()["detail"] == (
        "Sunra finished, but the file could not be fetched. Press Retry to try again.")

    async def lost_without_cost(prompt, **kwargs):
        raise media.PaidButNotDelivered("The finished picture never arrived.")

    monkeypatch.setattr(media, "generate_image", lost_without_cost)
    answer = make(client, kind="cast")
    assert answer.status_code == 409, answer.text
    assert answer.json()["detail"] == "The finished picture never arrived."

    # The money was spent, so both stay in the ledger (the second at the
    # table price, its answer gave none); neither left a file behind.
    assert [(e.pipeline_id, e.video_id, e.cost_usd, e.units, e.unit_kind, e.input_tokens, e.reason)
            for e in look_events(session)] == [
        (pid, None, approx(0.05), 1, "images", 120,
         "Look picture — places (paid for, but the file never arrived)"),
        (None, None, approx(IMAGE_PRICE), 1, "images", 0,
         "Look picture — characters (paid for, but the file never arrived)"),
    ]
    assert storage.list("looks/") == before


def test_the_price_comes_from_the_chosen_image_model(client, session):
    assert client.get("/api/looks/price").json() == {
        "usd": approx(IMAGE_PRICE), "model": "gemini-nano-banana-2.1", "name": "Nano Banana 2.1",
        "practice": True}

    settings = get_settings(session)
    settings.practice_mode = False
    settings.image_provider, settings.image_model = "openrouter", "acme/fancy-pictures"
    settings.model_prices = {"acme/fancy-pictures": {
        "rates": {"per_image": 0.05}, "name": "Fancy Pictures", "price_text": "$0.05 a picture",
        "source": "list"}}
    session.add(settings)
    session.commit()
    assert client.get("/api/looks/price").json() == {
        "usd": approx(0.05), "model": "acme/fancy-pictures", "name": "Fancy Pictures",
        "practice": False}

    settings.image_model = "acme/unpriced-pictures"  # in neither the table nor the store
    session.add(settings)
    session.commit()
    assert client.get("/api/looks/price").json() == {
        "usd": None, "model": "acme/unpriced-pictures", "name": "acme/unpriced-pictures",
        "practice": False}


def test_a_recipe_saves_its_look_and_refuses_a_key_that_is_not_a_look_picture(client):
    created = client.post("/api/pipelines", json=PIPELINE)
    assert created.status_code == 201, created.text
    recipe = created.json()
    # A new recipe starts with the switch on and nothing made yet.
    assert {k: recipe[k] for k in LOOK_FIELDS} == {
        "match_look": True, "look_setting_words": "", "look_cast_words": "",
        "look_setting_key": None, "look_cast_key": None}
    pid = recipe["id"]
    look = {"match_look": False, "look_setting_words": "cosy forests",
            "look_cast_words": "big round eyes", "look_setting_key": f"looks/{uuid4().hex}.png",
            "look_cast_key": f"looks/{uuid4().hex}-practice.png"}

    def saved() -> dict:
        found = client.get(f"/api/pipelines/{pid}").json()
        return {k: found[k] for k in LOOK_FIELDS}

    edited = client.put(f"/api/pipelines/{pid}", json={**recipe, **look})
    assert edited.status_code == 200, edited.text
    assert saved() == look
    made = client.post("/api/pipelines", json={**PIPELINE, **look})
    assert made.status_code == 201, made.text
    assert {k: made.json()[k] for k in LOOK_FIELDS} == look

    # These keys are read from disk and sent to a provider, so only look pictures pass.
    for field in ("look_setting_key", "look_cast_key"):
        for bad in ("../x.png", "assets/1/appearance.png"):
            for answer in (client.post("/api/pipelines", json={**PIPELINE, field: bad}),
                           client.put(f"/api/pipelines/{pid}", json={**recipe, **look, field: bad})):
                assert (answer.status_code, answer.json()["detail"]) == (422, BAD_RECIPE_KEY)
    assert saved() == look  # a refused edit changed nothing
    assert len(client.get("/api/pipelines").json()) == 2  # a refused recipe was not made


def test_a_suggested_recipe_never_picks_pictures(client):
    answer = {**PIPELINE, "match_look": False, "look_setting_words": "misty hills",
              "look_cast_words": "all ages", "look_setting_key": f"looks/{uuid4().hex}.png",
              "look_cast_key": "../secret.png"}
    with helper.suggest_agent.override(model=fake_model(answer)):
        suggested = client.post("/api/pipelines/suggest", json={"description": "Calm nature facts"})
    assert suggested.status_code == 200, suggested.text
    body = suggested.json()
    assert (body["match_look"], body["look_setting_key"], body["look_cast_key"]) == (True, None, None)
    assert (body["look_setting_words"], body["look_cast_words"]) == ("misty hills", "all ages")


def test_a_video_is_drawn_to_match_the_look_pictures_and_its_clips_are_unchanged(
    session, config, monkeypatch
):
    looks = [b"LOOK-PLACES", b"LOOK-CAST"]
    recipe = make_pipeline(session, match_look=True, look_setting_key=put_look(config, looks[0]),
                           look_cast_key=put_look(config, looks[1]))  # practice; smooth scenes on
    pictures = ("appearance-practice", "style-practice")
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=pictures)
    theo = add_asset(session, config, recipe, "Theo", role="sidekick", pictures=pictures)
    library = add_asset(session, config, recipe, "Old library", "environment",
                        pictures=("appearance-practice",))
    seen = spy_media(monkeypatch, paid=True)
    video = queue_video(session, recipe)

    with fake_text_agents(plan=smooth_plan([mira.id, theo.id, library.id], [mira.id, theo.id],
                                           [library.id])):
        asyncio.run(pipeline.advance(session, video, config))  # plan
        asyncio.run(pipeline.advance(session, video, config))  # thumbnail, frames, clips

    session.refresh(video)
    assert video.status == "reviewing", video.error
    face = {name: pic(name, pictures[0]) for name in ("Mira", "Theo", "Old library")}
    outfit = {name: pic(name, pictures[1]) for name in ("Mira", "Theo")}
    thumb = Storage(config.media_dir).path(f"videos/{video.id}/thumb.png").read_bytes()
    thumb_call, *frame_calls = of_kind(seen, "image")

    # Thumbnail: the plan's looks as today, then the look pictures (places, characters).
    assert thumb_call.refs == [face["Mira"], face["Theo"], face["Old library"], *looks]
    both = last_paragraph(thumb_call.prompt)
    assert thumb_call.prompt == f'{PLAN["thumbnail_prompt"]}\n\n{both}'
    assert LOOK_PHRASE in both and "sample place" in both and "characters" in both
    assert [e.reason for e in events_for(session, video) if e.stage == "thumbnail"] == [
        "Thumbnail picture, 5 reference pictures"]

    # Frames: the scene's cast and setting, then the look pictures, cut to 5, then the thumbnail.
    cast = [face["Mira"], outfit["Mira"], face["Theo"], outfit["Theo"]]
    want = {  # scene → (references, who is named, which look pictures were sent)
        0: ([*cast, face["Old library"], thumb], "Mira (narrator fox), Theo (sidekick), Old library",
            "none"),  # no room left: today's call
        1: ([*cast, looks[0], thumb], "Mira (narrator fox), Theo (sidekick)", "places"),
        2: ([face["Old library"], *looks, thumb], "Old library", "both"),
    }
    assert sorted(frame_of(c.prompt) for c in frame_calls) == sorted(FRAMES)
    for call in frame_calls:
        marker = frame_of(call.prompt)
        refs, names, sent = want[int(marker[6])]
        assert call.refs == refs, marker
        today = f"{STYLE}\n\n{FRAMES[marker]}\n\nIn this picture: {names}."
        if sent == "none":
            assert call.prompt == today, marker
            continue
        sentence = last_paragraph(call.prompt)
        assert call.prompt == f"{today}\n\n{sentence}", marker
        if sent == "both":
            assert sentence == both, marker  # the thumbnail's sentence
        else:  # it names only the picture that was sent
            assert LOOK_PHRASE in sentence and "sample place" in sentence, marker
            assert "character" not in sentence.lower(), marker

    # Clips: exactly today's calls, animated from their frames with the faces alone.
    narration = [s["narration"] for s in PLAN["scenes"]]
    prompts = [s["prompt"] for s in PLAN["scenes"]]
    clips = of_kind(seen, "clip")
    assert [[as_bytes(r) for r in c.refs] for c in clips] == [
        [face["Mira"], face["Theo"]], [face["Mira"], face["Theo"]], []]
    pair = "\n\nIn this scene: Mira (narrator fox), Theo (sidekick)."
    assert [c.prompt for c in clips] == [
        f'{STYLE}\n\n{prompts[0]}{pair}\n\nNarration: "{narration[0]}"',
        f'{STYLE}\n\n{prompts[1]}{pair}\n\nNarration: "{narration[1]}"',
        f'{STYLE}\n\n{prompts[2]}\n\nNarration: "{narration[2]}"',
    ]
    assert not any(look in c.frames for c in clips for look in looks)


def test_a_real_video_sends_only_the_usable_look_pictures_and_names_only_those(
    session, config, monkeypatch
):
    places = put_look(config, b"LOOK-PLACES", practice=False)
    gone = put_look(config, None, practice=False)  # saved on the recipe, but its file is gone
    recipe = make_pipeline(session, keyframes=False, match_look=True, look_setting_key=places,
                           look_cast_key=gone)
    video = queue_video(session, recipe)
    with fake_text_agents():
        asyncio.run(pipeline.advance(session, video, config))  # planned in practice mode
    set_practice(session, False)
    seen = spy_media(monkeypatch, paid=True)

    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    [thumb_call] = of_kind(seen, "image")
    assert thumb_call.refs == [b"LOOK-PLACES"]
    sentence = last_paragraph(thumb_call.prompt)
    assert thumb_call.prompt == f'{PLAN["thumbnail_prompt"]}\n\n{sentence}'
    assert LOOK_PHRASE in sentence and "sample place" in sentence
    assert "character" not in sentence.lower()
    assert [e.reason for e in events_for(session, video) if e.stage == "thumbnail"] == [
        "Thumbnail picture, 1 reference picture"]
    thumb = Storage(config.media_dir).path(f"videos/{video.id}/thumb.png").read_bytes()
    # Frame-less clips are today's reference call: the thumbnail alone.
    assert [[as_bytes(r) for r in c.refs] for c in of_kind(seen, "clip")] == [[thumb]] * 3
