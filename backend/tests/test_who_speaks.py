"""V1: who speaks — a narrator or the characters (docs/09-who-speaks.md, "Manager decisions").

No network, no money: practice mode with the media calls spied or replaced, scripted text agents.
Interfaces from the contract (M1-M6):
- Recipe fields `voice_style` ("legacy" | "narrator" | "characters"), `narrator_name`,
  `narrator_voice_prompt`; an edit is `PUT /api/pipelines/{id}`.
- The planner's answer may carry `cast: [{name, voice, look, asset_id}]` and per scene
  `lines: [{speaker, how, text}]`; the saved plan adds `voice_style` and, in narrator mode only,
  `narrator: {name, voice}`.
- `app.clip_audio.said_line(line)` and `app.clip_audio.invented_people(plan, scene)`.
- "legacy" is today's behaviour byte for byte: the legacy pins below were captured from the code
  as it was on 2026-11-28, before any V1 code existed.
"""

import asyncio

import pytest

from app import pipeline, stitch
from app.agents.brief import brief_prompt
from app.agents.reviewer import review_prompt
from app.models import Asset, Clip, Pipeline, Video
from fakes import BETTER_PROMPT, GOOD_REVIEW, PLAN, fake_text_agents, flag_clip
from test_api import PIPELINE
from test_assets import PROMPT_BEFORE_ASSETS, add_asset, pic
from test_engine import advance_until_rest, events_for, make_pipeline, queue_video
from test_keyframes import FRAMES, frame_of, of_kind, smooth_plan, spy_media
from test_voiceover import spy_speech

NOVA_VOICE = "a warm, clear female voice, friendly and calm, at a steady pace"
INSTRUCTIONS = PROMPT_BEFORE_ASSETS.split("\nRecipe: ")[0]  # the planner agent's instructions
STYLE = PLAN["style_bible"]
PROMPTS = [scene["prompt"] for scene in PLAN["scenes"]]
NARRATION = [scene["narration"] for scene in PLAN["scenes"]]

CHARACTERS_LINE = "Who speaks: the characters, like a scene from a show; no narrator"
CHARACTERS_RULE = (
    "Per scene, list in asset_ids the numbers shown in it (at most 2 characters and 1 setting); "
    "leave it empty when no asset fits. Assets are optional — never force them in."
)
CHARACTERS_CLOSE = (
    "The characters speak on screen, each in their own voice, like a scene from a show. List the "
    "cast once: a character from the list above by its name and asset_id; anyone you invent with a "
    "name, a look and a voice, each a short phrase. Give each scene its lines in order: the speaker "
    "(a cast name, exactly as in the cast), how it is said (a word or two, such as \"warmly\" or "
    "\"in a whisper\") and the words. At most 3 speakers per scene, and at most 2 of the recipe's "
    "characters speak or appear in one scene. All of a scene's lines together keep to about two "
    "words per second of the scene, or they will be cut off. A scene may have no lines. Leave "
    "narration and speaker_id empty. In the thumbnail prompt, describe invented people with their "
    "cast look words."
)
REVIEW_SENTENCE = (
    "A better prompt describes only what is seen: the spoken lines are added to it separately, "
    "so leave them out."
)
NO_DIALOGUE = "No dialogue in this scene: natural sound and music only."
DIALOGUE_0 = (
    "Dialogue, spoken on screen, in this order:\n"
    'Mira says warmly: "We found it."\n'
    'Arun says: "Let\'s go."\n'
    'Mira says in a whisper: "Quietly now."\n'
    "Voices: Mira — a bright, quick voice. Arun — a slow, deep voice.\n"
    "No narrator and no voice-over."
)
DIALOGUE_1 = (  # nobody with voice words: no Voices line
    "Dialogue, spoken on screen, in this order:\n"
    'Pip says: "Hello?"\n'
    'Ghost says: "Boo."\n'
    "No narrator and no voice-over."
)

# brief_prompt(PIPELINE + "Keep it upbeat.", no lessons, no titles, the three ASSETS, real mode).
LEGACY_BRIEF_WITH_ASSETS = (
    "Recipe: Space facts\nTopic: astronomy\nGoal: grow subscribers\nAudience: curious teens\n"
    "Region and language notes: —\nGenre and tone: educational\nArt style: bold cartoon\n"
    "Target length: about 30 seconds in total\nExtra notes: Keep it upbeat.\n\n"
    "Characters and settings you can use (refer to them by number):\n"
    "- [1] Mira — character. Role: narrator fox. Kind, curious. Voice: yes\n"
    "- [2] Bo — character.\n"
    "- [3] Old library — setting. Dusty shelves.\n"
    "Per scene, list in asset_ids the numbers shown in it (at most 2 characters and 1 setting); "
    "set speaker_id to the character who speaks that scene's narration, only one marked "
    "\"Voice: yes\"; leave both empty when no asset fits. Assets are optional — never force them in."
    "\n\nLessons (follow these):\n- (none yet)\n\n"
    "Recent titles for this recipe (do not repeat these):\n- (none yet)\n\n"
    "Use 10 scenes. Each scene is one clip of about 3 seconds: any whole number from 3 to 3, "
    "chosen to suit the scene. Together they should come close to the target length.\n"
    "For each scene, also describe its start frame and its end frame: the scene's first and last "
    "moment, each as one still picture (who is where, pose, framing and light — the same "
    "characters and setting as the scene). Set continues when a scene picks up exactly where the "
    "previous scene ended, with no cut; then its start_frame may be empty, because that start is "
    "the previous scene's end frame."
)
# review_prompt for PLAN's three 3-second clips.
LEGACY_REVIEW = (
    "Planned title: Why cats always land on their feet\n"
    "Planned hook: Drop a cat upside down. Watch closely.\n"
    "Scenes in order (index, time in the video, what should happen):\n"
    "- Clip 0, 00:00–00:03: SCENE-ONE: a cat falls upside down from a sofa.\n"
    "- Clip 1, 00:03–00:06: SCENE-TWO: the cat twists its front half, then its back.\n"
    "- Clip 2, 00:06–00:09: SCENE-THREE: the cat lands softly on all four paws.\n"
    "Use the clip index above when naming a bad clip."
)


def line(speaker: str, text: str, how: str = "") -> dict:
    return {"speaker": speaker, "how": how, "text": text}


def member(name: str, *, voice: str = "", look: str = "", asset_id: int | None = None) -> dict:
    return {"name": name, "voice": voice, "look": look, "asset_id": asset_id}


def talking_plan(cast: list[dict], *scenes: tuple[list[int], int | None, list[dict]]) -> dict:
    """PLAN with a cast and (asset_ids, speaker_id, lines) per scene. Narration stays, as a
    planner might wrongly send it."""
    return {**PLAN, "cast": cast, "scenes": [
        {**s, "asset_ids": ids, "speaker_id": speaker, "lines": lines}
        for s, (ids, speaker, lines) in zip(PLAN["scenes"], scenes)]}


def who_speaks(recipe: dict) -> tuple:
    return recipe["voice_style"], recipe["narrator_name"], recipe["narrator_voice_prompt"]


def characters_video(session, config, **fields):
    """A characters recipe with Mira (ready, with a usable voice) and one queued video."""
    recipe = make_pipeline(session, voice_style="characters", **fields)
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox",
                     pictures=("appearance-practice",), voice_prompt="an old, slow voice",
                     voice_id="practice-voice-1")
    return recipe, mira, queue_video(session, recipe)


def dialogue_plan(mira_id: int) -> dict:
    return talking_plan(
        [member("Mira", voice="a squeaky voice", asset_id=mira_id),
         member("Arun", voice=" a slow, deep voice. ", look="a tall man in a yellow coat"),
         member("Pip"),
         member("Zoe", voice="a soft voice", look="a girl in a red raincoat")],  # never speaks
        ([], mira_id, [line("Mira", "We found it.", "warmly"), line("Arun", "Let's go."),
                       line("Mira", "Quietly now.", "in a whisper")]),
        ([], None, [line("Pip", "Hello?"), line("Ghost", "Boo.")]),  # Ghost is not in the cast
        ([], None, []),
    )


def test_a_recipe_saves_who_speaks_and_presets_pick_a_narrator_or_the_characters(client):
    made = client.post("/api/pipelines", json=PIPELINE)
    assert made.status_code == 201, made.text
    recipe = made.json()
    assert who_speaks(recipe) == ("legacy", "Nova", NOVA_VOICE)

    edit = {**recipe, "voice_style": "narrator", "narrator_name": "Sol",
            "narrator_voice_prompt": "a calm, low voice"}
    saved = client.put(f"/api/pipelines/{recipe['id']}", json=edit)
    assert saved.status_code == 200, saved.text
    assert who_speaks(client.get(f"/api/pipelines/{recipe['id']}").json()) == (
        "narrator", "Sol", "a calm, low voice")
    talking = client.post("/api/pipelines", json={**PIPELINE, "voice_style": "characters"})
    assert talking.status_code == 201, talking.text
    assert who_speaks(talking.json()) == ("characters", "Nova", NOVA_VOICE)
    assert client.put(f"/api/pipelines/{recipe['id']}",
                      json={**edit, "voice_style": "both"}).status_code == 422
    assert client.post("/api/pipelines", json={**PIPELINE, "voice_style": "chorus"}).status_code == 422

    presets = {p["name"]: p for p in client.get("/api/presets").json()}
    narrated = [presets[name] for name in ("Educational", "Animals", "Motivation", "Facts")]
    assert [p["voice_style"] for p in narrated] == ["narrator"] * 4
    names = [p["narrator_name"].strip() for p in narrated]
    voices = [p["narrator_voice_prompt"].strip() for p in narrated]
    assert all(names) and all(voices), (names, voices)
    assert len(set(names)) == 4 and len(set(voices)) == 4, (names, voices)  # each its own narrator
    assert who_speaks(presets["Comedy"]) == ("characters", "Nova", NOVA_VOICE)
    for preset in presets.values():  # each still saves exactly as it is
        assert who_speaks(client.post("/api/pipelines", json=preset).json()) == who_speaks(preset)


def test_the_brief_says_who_speaks_and_legacy_stays_byte_for_byte():
    offered = [
        Asset(id=1, pipeline_id=1, kind="character", name="Mira", role="narrator fox",
              description="Kind, curious.", voice_id="voice_mira", appearance_key="assets/1/a.png"),
        Asset(id=2, pipeline_id=1, kind="character", name="Bo", appearance_key="assets/2/a.png"),
        Asset(id=3, pipeline_id=1, kind="environment", name="Old library",
              description="Dusty shelves.", appearance_key="assets/3/a.png"),
    ]

    def brief(assets=offered, **fields) -> str:
        recipe = Pipeline.model_validate({**PIPELINE, "extra_notes": "Keep it upbeat.", **fields})
        return brief_prompt(recipe, [], [], assets, practice_mode=False)

    def after_art_style(text: str) -> str:
        lines = text.splitlines()
        return lines[lines.index("Art style: bold cartoon") + 1]

    assert brief() == LEGACY_BRIEF_WITH_ASSETS
    assert brief(voice_style="legacy", narrator_name="Sol") == LEGACY_BRIEF_WITH_ASSETS

    narrated = brief(voice_style="narrator")
    who = f"Who speaks: a narrator, Nova ({NOVA_VOICE})"
    assert after_art_style(narrated) == who
    # Nothing else changes: "Voice: yes" and the speaker_id rule still apply (A1/A3).
    assert narrated.replace(who + "\n", "", 1) == LEGACY_BRIEF_WITH_ASSETS
    assert after_art_style(brief(voice_style="narrator", narrator_name="Sol",
                                 narrator_voice_prompt="a calm, low voice")) == (
        "Who speaks: a narrator, Sol (a calm, low voice)")
    assert after_art_style(brief(voice_style="narrator", narrator_name="  ",
                                 narrator_voice_prompt="")) == "Who speaks: a narrator, Nova"

    talking = brief(voice_style="characters")
    assert after_art_style(talking) == CHARACTERS_LINE
    assert talking.endswith("\n" + CHARACTERS_CLOSE)
    old_rule = next(t for t in LEGACY_BRIEF_WITH_ASSETS.splitlines() if t.startswith("Per scene"))
    # Everything before the closing paragraph is legacy's, with three changes.
    assert talking[: talking.index(CHARACTERS_CLOSE)].rstrip("\n") == (
        LEGACY_BRIEF_WITH_ASSETS
        .replace("Art style: bold cartoon\n", f"Art style: bold cartoon\n{CHARACTERS_LINE}\n")
        .replace(" Voice: yes", "")
        .replace(old_rule, CHARACTERS_RULE))
    bare = brief(assets=[], voice_style="characters")
    assert after_art_style(bare) == CHARACTERS_LINE and bare.endswith("\n" + CHARACTERS_CLOSE)
    assert "Per scene" not in bare


def test_the_brief_adds_the_look_words_only_while_videos_match_the_look():
    # docs/16: the look words follow "Art style:"; off, or with no words, it is today's brief.
    offered = [
        Asset(id=1, pipeline_id=1, kind="character", name="Mira", role="narrator fox",
              description="Kind, curious.", voice_id="voice_mira", appearance_key="assets/1/a.png"),
        Asset(id=2, pipeline_id=1, kind="character", name="Bo", appearance_key="assets/2/a.png"),
        Asset(id=3, pipeline_id=1, kind="environment", name="Old library",
              description="Dusty shelves.", appearance_key="assets/3/a.png"),
    ]

    def brief(**fields) -> str:
        recipe = Pipeline.model_validate({**PIPELINE, "extra_notes": "Keep it upbeat.", **fields})
        return brief_prompt(recipe, [], [], offered, practice_mode=False)

    words = {"look_setting_words": "cosy forests, small villages",
             "look_cast_words": "different ages, big round eyes"}
    places = "Typical places: cosy forests, small villages"
    cast = "Characters vary: different ages, big round eyes"
    art = "Art style: bold cartoon\n"

    def with_lines(*lines: str) -> str:
        return LEGACY_BRIEF_WITH_ASSETS.replace(art, art + "".join(f"{t}\n" for t in lines), 1)

    assert brief(match_look=True, **words) == with_lines(places, cast)
    assert brief(match_look=True, look_setting_words=words["look_setting_words"]) == with_lines(places)
    assert brief(match_look=True, look_cast_words=words["look_cast_words"]) == with_lines(cast)
    assert brief(match_look=False, **words) == LEGACY_BRIEF_WITH_ASSETS
    assert brief(match_look=True) == LEGACY_BRIEF_WITH_ASSETS
    narrated = brief(match_look=True, voice_style="narrator", **words).splitlines()
    at = narrated.index("Art style: bold cartoon")
    assert narrated[at + 1:at + 4] == [places, cast, f"Who speaks: a narrator, Nova ({NOVA_VOICE})"]


def test_a_characters_plan_is_clamped_to_the_cast_the_recipe_offers(session, config):
    recipe = make_pipeline(session, voice_style="characters", narrator_name="Sol")
    ready = {"pictures": ("appearance-practice",)}
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox",
                     voice_id="practice-voice-1", **ready)
    bo = add_asset(session, config, recipe, "Bo", **ready)
    cy = add_asset(session, config, recipe, "Cy", **ready)
    library = add_asset(session, config, recipe, "Old library", "environment", **ready)
    zed = add_asset(session, config, recipe, "Zed", active=False, **ready)  # not offered
    video = queue_video(session, recipe)
    arun = {"voice": "a slow, deep voice", "look": "a tall man in a yellow coat"}
    answer = talking_plan(
        [member("Mira the fox", voice="a bright voice", asset_id=mira.id),
         member("Bo", asset_id=bo.id), member("Cy", asset_id=cy.id),
         member("Arun", **arun, asset_id=zed.id),
         member("Gus", asset_id=library.id)],  # a setting is not a character
        ([library.id, bo.id], mira.id,
         [line("Arun", "Let's go."), line("Mira the fox", "We found it.", "warmly")]),
        ([], None, [line("Cy", "One."), line("Bo", "Two."), line("Mira the fox", "Three.")]),
        ([bo.id, 999], mira.id, []),
    )

    with fake_text_agents(plan=answer) as calls:
        asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "generating", video.error
    prompt = calls["planner"][0].prompt
    assert prompt.startswith(INSTRUCTIONS + "\n")  # the agent's instructions never change
    assert CHARACTERS_LINE in prompt.splitlines()
    plan = video.plan
    assert plan["voice_style"] == "characters" and "narrator" not in plan
    assert plan["cast"] == [
        member("Mira", voice="a bright voice", asset_id=mira.id),  # the asset's exact name
        member("Bo", asset_id=bo.id), member("Cy", asset_id=cy.id),
        member("Arun", **arun), member("Gus")]
    scenes = plan["scenes"]
    assert [(s["narration"], s["speaker_id"]) for s in scenes] == [("", None)] * 3
    assert [s["lines"] for s in scenes] == [
        [line("Arun", "Let's go."), line("Mira", "We found it.", "warmly")],
        [line("Cy", "One."), line("Bo", "Two."), line("Mira", "Three.")],  # never dropped
        []]
    # Offered speakers first, in order of their first line, then today's cap (2 + 1).
    assert [s["asset_ids"] for s in scenes] == [[mira.id, library.id, bo.id], [cy.id, bo.id], [bo.id]]


@pytest.mark.parametrize(("name", "voice", "said_by", "saved"), [
    ("  Sol  ", "  a calm, low voice  ", "Sol (a calm, low voice)", {"name": "Sol", "voice": "a calm, low voice"}),
    ("   ", "", "Nova", {"name": "Nova", "voice": ""}),
], ids=["named", "blank"])
def test_a_narrator_recipe_names_its_narrator_in_the_brief_the_plan_and_every_clip(
    session, config, monkeypatch, name, voice, said_by, saved
):
    recipe = make_pipeline(session, voice_style="narrator", narrator_name=name,
                           narrator_voice_prompt=voice, keyframes=False)
    seen = spy_media(monkeypatch, paid=True)
    video = queue_video(session, recipe)
    answer = talking_plan([member("Arun", voice="a slow, deep voice")],
                          ([], None, [line("Arun", "Hi.")]), ([], None, []), ([], None, []))

    with fake_text_agents(plan=answer) as calls:
        asyncio.run(pipeline.advance(session, video, config))  # plan
        recipe.narrator_name = "Changed later"  # waits for the next video
        session.add(recipe)
        session.commit()
        asyncio.run(pipeline.advance(session, video, config))  # make

    session.refresh(video)
    assert video.status == "reviewing", video.error
    brief = calls["planner"][0].prompt.splitlines()
    assert brief[brief.index("Art style: bold cartoon") + 1] == f"Who speaks: a narrator, {said_by}"
    plan = video.plan
    assert (plan["voice_style"], plan["narrator"]) == ("narrator", saved)
    assert plan["cast"] == [] and [s["lines"] for s in plan["scenes"]] == [[], [], []]
    assert [s["narration"] for s in plan["scenes"]] == NARRATION
    assert [c.prompt for c in of_kind(seen, "clip")] == [
        f'{STYLE}\n\n{p}\n\nNarration, spoken by {said_by}: "{n}"' for p, n in zip(PROMPTS, NARRATION)]


@pytest.mark.parametrize("saved", ["legacy", "before this feature"])
def test_a_legacy_video_keeps_todays_brief_clip_and_frame_prompts(session, config, monkeypatch, saved):
    recipe = make_pipeline(session)  # every existing recipe reads as legacy; smooth scenes on
    ready = {"pictures": ("appearance-practice",)}
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", **ready)
    library = add_asset(session, config, recipe, "Old library", "environment", **ready)
    seen = spy_media(monkeypatch, paid=True)
    video = queue_video(session, recipe)
    smooth = smooth_plan([mira.id, library.id], [], [library.id])
    answer = {**smooth, "cast": [member("Arun", voice="a slow, deep voice", look="a tall man")],
              "scenes": [{**s, "lines": [line("Arun", "Hi.")]} for s in smooth["scenes"]]}

    with fake_text_agents(plan=answer) as calls:
        asyncio.run(pipeline.advance(session, video, config))  # plan

    session.refresh(video)
    assert "Who speaks" not in calls["planner"][0].prompt
    plan = video.plan
    assert (plan["voice_style"], plan["cast"], "narrator" in plan) == ("legacy", [], False)
    assert [s["lines"] for s in plan["scenes"]] == [[], [], []]
    if saved == "before this feature":  # no voice_style, cast or lines at all
        old = {k: v for k, v in plan.items() if k not in ("voice_style", "cast")}
        old["scenes"] = [{k: v for k, v in s.items() if k != "lines"} for s in plan["scenes"]]
        video.plan = old
        session.add(video)
    # Decided by the saved plan, not the recipe: a flipped switch waits for the next video.
    recipe.voice_style, recipe.narrator_name = "characters", "Sol"
    session.add(recipe)
    session.commit()

    asyncio.run(pipeline.advance(session, video, config))  # frames and clips

    session.refresh(video)
    assert video.status == "reviewing", video.error
    assert [c.prompt for c in of_kind(seen, "clip")] == [
        f'{STYLE}\n\n{PROMPTS[0]}\n\nIn this scene: Mira (narrator fox).\n\nNarration: "{NARRATION[0]}"',
        f'{STYLE}\n\n{PROMPTS[1]}\n\nNarration: "{NARRATION[1]}"',
        f'{STYLE}\n\n{PROMPTS[2]}\n\nNarration: "{NARRATION[2]}"',
    ]
    pictures = {frame_of(c.prompt): c.prompt for c in of_kind(seen, "image") if frame_of(c.prompt)}
    shown = {"FRAME-0-START": "Mira (narrator fox), Old library", "FRAME-0-END": "Mira (narrator fox), Old library",
             "FRAME-1-START": None, "FRAME-1-END": None, "FRAME-2-END": "Old library"}
    assert pictures == {
        marker: f"{STYLE}\n\n{FRAMES[marker]}" + (f"\n\nIn this picture: {names}." if names else "")
        for marker, names in shown.items()}


def test_a_characters_video_tells_each_clip_its_dialogue_and_voices_and_speaks_nothing_itself(
    session, config, monkeypatch
):
    recipe, mira, video = characters_video(session, config, keyframes=False)
    seen = spy_media(monkeypatch, paid=True)
    said = spy_speech(monkeypatch)
    mixed: list = []
    monkeypatch.setattr(stitch, "mix_voice", lambda *args: mixed.append(args))

    with fake_text_agents(plan=dialogue_plan(mira.id), reviews=(flag_clip(0), GOOD_REVIEW)) as calls:
        asyncio.run(pipeline.advance(session, video, config))  # plan
        mira.voice_prompt = "a bright, quick voice."  # the asset's current words beat the cast's
        session.add(mira)
        session.commit()
        advance_until_rest(session, video, config)  # make, review → remake clip 0, review

    # The clip model makes every voice: no speech call, no mix, no voice cost.
    assert (said, mixed) == ([], [])
    assert [e for e in events_for(session, video) if e.stage == "voice"] == []
    assert video.status == "awaiting_approval", video.error
    in_scene_0 = "In this scene: Mira (narrator fox), Arun (a tall man in a yellow coat)."
    assert [c.prompt for c in of_kind(seen, "clip")] == [
        f"{STYLE}\n\n{PROMPTS[0]}\n\n{in_scene_0}\n\n{DIALOGUE_0}",
        f"{STYLE}\n\n{PROMPTS[1]}\n\nIn this scene: Pip.\n\n{DIALOGUE_1}",
        f"{STYLE}\n\n{PROMPTS[2]}\n\n{NO_DIALOGUE}",
        f"{STYLE}\n\n{BETTER_PROMPT}\n\n{in_scene_0}\n\n{DIALOGUE_0}",  # a remake keeps its lines
    ]
    review = calls["reviewer"][0].prompt.splitlines()
    assert {'  Mira says warmly: "We found it."', '  Ghost says: "Boo."'} <= set(review)
    assert review[-1] == REVIEW_SENTENCE


def test_frame_pictures_name_invented_speakers_by_their_look_and_show_offered_speakers_faces(
    session, config, monkeypatch
):
    recipe, mira, video = characters_video(session, config)  # smooth scenes on
    seen = spy_media(monkeypatch, paid=True)
    said = spy_speech(monkeypatch)
    frames = smooth_plan([], [], [])["scenes"]
    answer = dialogue_plan(mira.id)
    answer["scenes"] = [{**s, **{k: f[k] for k in ("start_frame", "end_frame", "continues")}}
                        for s, f in zip(answer["scenes"], frames)]

    with fake_text_agents(plan=answer):
        asyncio.run(pipeline.advance(session, video, config))  # plan
        asyncio.run(pipeline.advance(session, video, config))  # frames and clips

    session.refresh(video)
    assert said == []  # Mira's lines are dialogue now, not a voice-over
    assert video.status == "reviewing", video.error
    pictures = {frame_of(c.prompt): c for c in of_kind(seen, "image") if frame_of(c.prompt)}
    shown = {"FRAME-0-START": "Mira (narrator fox), Arun (a tall man in a yellow coat)",
             "FRAME-0-END": "Mira (narrator fox), Arun (a tall man in a yellow coat)",
             "FRAME-1-START": "Pip", "FRAME-1-END": "Pip", "FRAME-2-END": None}
    assert {marker: call.prompt for marker, call in pictures.items()} == {
        marker: f"{STYLE}\n\n{FRAMES[marker]}" + (f"\n\nIn this picture: {names}." if names else "")
        for marker, names in shown.items()}
    # Mira speaks in scene 0, so she joined its asset_ids and her face rides along.
    assert pic("Mira", "appearance-practice") in pictures["FRAME-0-START"].refs
    assert pic("Mira", "appearance-practice") not in pictures["FRAME-1-START"].refs


def test_said_line_and_invented_people_are_one_rendering_for_clips_and_the_reviewer():
    from app import clip_audio

    assert clip_audio.said_line(line("Mira", "We found it.", "warmly")) == 'Mira says warmly: "We found it."'
    assert clip_audio.said_line(line("Arun", "Let's go.")) == 'Arun says: "Let\'s go."'
    plan = {"cast": [member("Mira", look="a red fox", asset_id=4),  # has a picture: not invented
                     member("Arun", look="a tall man in a yellow coat"),
                     member("Pip"), member("Zoe", look="a girl")]}  # Zoe has no line here
    scene = {"lines": [line("Pip", "Hi."), line("Mira", "Yo."), line("Arun", "Hey."),
                       line("Pip", "Again."), line("Ghost", "Boo.")]}
    assert clip_audio.invented_people(plan, scene) == ["Pip", "Arun (a tall man in a yellow coat)"]
    assert clip_audio.invented_people({"scenes": [{}]}, {"prompt": "p"}) == []  # a pre-feature plan


def test_the_review_prompt_lists_what_each_clip_says_except_in_legacy():
    clips = [Clip(video_id=1, index=i, prompt=p, seconds=3) for i, p in enumerate(PROMPTS)]

    def review(plan: dict) -> str:
        return review_prompt(Video(pipeline_id=1, title=PLAN["title"], plan=plan), clips)

    assert review(PLAN) == LEGACY_REVIEW  # a plan saved before this feature
    assert review({**PLAN, "voice_style": "legacy", "cast": []}) == LEGACY_REVIEW
    clip_lines = LEGACY_REVIEW.splitlines()[3:6]
    head, tail = LEGACY_REVIEW.splitlines()[:3], LEGACY_REVIEW.splitlines()[6]

    narrated = {**PLAN, "voice_style": "narrator", "narrator": {"name": "Sol", "voice": ""}, "cast": [],
                "scenes": [{**s, "lines": [], "narration": n}
                           for s, n in zip(PLAN["scenes"], (NARRATION[0], "", NARRATION[2]))]}
    assert review(narrated) == "\n".join([
        *head,
        clip_lines[0], f'  Says: "{NARRATION[0]}"',
        clip_lines[1],
        clip_lines[2], f'  Says: "{NARRATION[2]}"',
        tail, REVIEW_SENTENCE])

    talking = {**PLAN, "voice_style": "characters", "cast": [member("Mira"), member("Arun")],
               "scenes": [{**s, "narration": "", "lines": lines} for s, lines in zip(PLAN["scenes"], (
                   [line("Mira", "We found it.", "warmly"), line("Arun", "Let's go.")], [],
                   [line("Pip", "Bye.")]))]}
    assert review(talking) == "\n".join([
        *head,
        clip_lines[0], '  Mira says warmly: "We found it."', '  Arun says: "Let\'s go."',
        clip_lines[1],
        clip_lines[2], '  Pip says: "Bye."',
        tail, REVIEW_SENTENCE])
