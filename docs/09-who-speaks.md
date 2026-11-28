# Feature: who speaks — a narrator, or the characters

Owner's request (2026-11-28): "there are 2 types, character driven videos where characters
make sound, or narration driven, this needs to be a part of a recipe." It carries over to
Google, OpenRouter, Sunra and OpenAI-compatible. On how: "I already liked how it was currently
… the voice didn't change. I think for now, very simple." "The separate mode would just be
because of the prompt you give to the video model, because the video model is the one that's
going to be making the voices either way." "We want the narrators to have names, like how
OpenAI all have it, in hopes that the video model keeps the voice the same … a name and a
descriptive voice prompt." Characters: "like a scene from a show or a movie where different
characters have dialogue and voices. Without the character references … it would be
prompt-based … we don't really have audio references, and we're not going to put that yet."
Picked approach A (below). On approval: "keep a legacy system as well as a toggleable switch"
— so today's behaviour stays as its own setting, behind a per-recipe switch (see Recipe).

API facts: `docs/research.md` §1 (Omni dialogue, 2026-11-28) and `docs/research-providers.md`
("Native spoken dialogue in video", OpenRouter frame positions). They win over this doc.

## Intent

Each recipe says who speaks in its videos. **A narrator** (today's videos, plus a named
narrator with a voice description so the clip model keeps one voice) or **the characters**
(a scene from a show: several people talk on screen, each with their own voice). Either way
the clip model makes the voices; the mode only changes what the planner writes and what the
clip prompt says. Repeating the same name and voice words in every clip is the consistency
trick; nothing guarantees it (research §1).

Goals: the recipe choice, with today's behaviour kept as "legacy" behind a switch; a named
narrator per recipe; dialogue scenes with a cast whose voice
(and, for invented people, look) words are identical in every clip; Google characters used as
the cast when the recipe has them; works with every video provider. Also, from the research:
OpenRouter models that take only a start frame stop getting an end frame.

Non-goals: audio references (Omni docs still refuse them, research §8); separate speech
(designed voices or another provider's voices) in "the characters" mode; a narrator inside a
characters video; timecodes; Sunra start-frame-only handling; skipping end-frame drawing for
start-only models (those frames are still drawn: a few cents); warning about models that make
no sound (for example `runway/gen-4.5` reports `generate_audio: false`) — the user's choice.
Anti-goals: any paid or real provider call; a change in how existing narrated videos are made
beyond the narrator line; new dependencies.

## Approaches (picked: A)

- **A. The plan carries the talking** (picked). The planner returns a cast (name, voice, look)
  and per scene a list of lines (who, how, words); code writes the clip prompt from them. The
  voice words are identical in every clip by construction, and a remade clip keeps its lines
  because the plan is looked up by index (as narration already is).
- B. The planner writes dialogue straight into each scene prompt — rejected: the voice words
  repeat only if the model copies them exactly, and a remake replaces the clip prompt with the
  reviewer's (`pipeline.py`, `clip.prompt = item.better_prompt`), so the lines are lost.

## Recipe

New `PipelineBase` fields (columns added in `db._NEW_COLUMNS["pipeline"]`, defaults match):
- `voice_style: Literal["legacy", "narrator", "characters"] = "legacy"`
  (`VARCHAR NOT NULL DEFAULT 'legacy'`). **"legacy" is exactly today's behaviour**: same
  brief byte for byte, same clip prompts, same review prompt, no cast or lines. Every
  existing recipe reads as "legacy". In the form it is a switch ("Choose who speaks", off =
  legacy); switching it on picks "narrator". One field, not a switch plus a style (planner's
  call: no combinations to test).
- `narrator_name: str = "Nova"` and `narrator_voice_prompt: str` with a default such as
  "a warm, clear woman's voice, friendly and calm, at a steady pace"; used only in
  "narrator". Each preset in `presets.py` gets the switch on and a fitting narrator; the
  comedy preset gets `"characters"` (builder words).

`Settings.narrator_voice` (the preset voice another provider's speech model uses) is a
different thing and does not change.

## Plan (`agents/planner.py`)

```python
class CastMember(BaseModel):
    name: str
    voice: str = ""             # how they sound: one short sentence, reused word for word
    look: str = ""              # invented people only; characters have pictures
    asset_id: int | None = None # an offered character, when this is one of them

class Line(BaseModel):
    speaker: str                # a cast name
    how: str = ""               # "warmly", "whispers"
    text: str

Scene.lines: list[Line] = []    # new
VideoPlan.cast: list[CastMember] = []  # new
```

Brief ("legacy": unchanged, no new line): one new line after "Art style" — `Who speaks: a narrator, Nova (a
warm, clear …)` or `Who speaks: the characters, like a scene from a show; no narrator`. In
"characters" mode the closing instructions say: list the cast once (offered characters by
name with their `asset_id`; invent anyone else with a name, a look and a voice); give each
scene its lines in order; at most 3 speakers per scene; all of a scene's lines together keep
to about two words per second of the scene; leave narration and speaker_id empty. In
"characters" mode the asset list does not need the "Voice: yes" marker or the speaker_id rule.
The V2 test that pins the no-assets brief byte for byte keeps passing unchanged ("legacy").

The brief also says: at most 2 of the recipe's characters speak or appear per scene (the Omni
reference cap), and the thumbnail prompt describes invented people with their cast look words.

After the run, code clamps by mode:
- "legacy" and "narrator": `cast = []`, every `lines = []` (today's clamps unchanged).
- "characters": every `narration = ""` and `speaker_id = None`; a cast `asset_id` that is not
  an offered character becomes `None`. An offered character who speaks in a scene is put into
  that scene's `asset_ids` first, inside the existing 2-character cap, so their face and name
  ride along; one who still does not fit keeps their lines, spoken with name and voice words
  only (planner's call after the builder check). Lines are never dropped.

The saved plan (`video.plan = plan.model_dump()`) also gets, by code, `"voice_style"` (every
mode) and, only in "narrator" mode, `"narrator": {"name": …, "voice": …}`, both copied from
the recipe snapshot, so a later recipe edit or a flipped switch waits for the next video.
Neither is part of the model's output schema. A plan without `"voice_style"` (saved before
this feature) is "legacy".

## What a clip is told (new `app/clip_audio.py`)

Move `pipeline._narration` here (pipeline.py is 761 lines) and add the dialogue branch; the
call site in `_generate` stays one line. Decided per scene from the saved plan, not the recipe:

- **Scene with lines** → no speech call, no mix. The prompt gets:
  ```
  Dialogue, spoken on screen, in this order:
  Mira says warmly: "We found it."
  Arun whispers: "Let's go."
  Voices: Mira — <voice>. Arun — <voice>.
  No narrator and no voice-over.
  ```
  `how` empty → `Mira says: "…"`. A speaker's voice is the asset's current `voice_prompt` when
  the cast member has a usable `asset_id` and that prompt is not empty, else the cast `voice`;
  no voice words → that speaker is left out of the Voices line. Invented speakers join the
  existing "In this scene:" line with their look: `Mira (a girl of about ten in a red
  raincoat)`. The same words join the start and end frame pictures' "In this picture:" line
  (`pipeline._draw_frames`), from one helper in `clip_audio.py`, because with Smooth scenes on
  (the default) the clip starts from those pictures (planner's call after the builder check).
- **Characters-mode scene with no lines** (plan has a cast) → `No dialogue in this scene:
  natural sound and music only.`
- **Scene with narration** → exactly today's branches (A3 designed voice and the non-Google
  narrator voice-over unchanged), except the plain "no speaker" line: with a saved
  `narrator` it becomes today's A1 shape, `Narration, spoken by Nova (<voice>): "…"`.
  "legacy" plans have no `narrator` and keep `Narration: "…"`, so a legacy video's clip
  prompts are byte for byte today's.

The up-front estimate needs no change: characters-mode scenes have no narration, so no
speech is reserved.

## Reviewer (`agents/reviewer.py`)

For "narrator" and "characters" plans only ("legacy" review prompts stay as today):
`review_prompt` adds what each clip should say (`Says: "…"` or `Mira, warmly: "…"`), so
cut-off or missing lines can be judged, and one sentence: a better prompt describes only what
is seen; spoken lines are added separately, so leave them out (otherwise remakes say them
twice). Put that sentence in the review prompt, not the agent instructions, so legacy stays put.

## OpenRouter start-frame-only models (`providers/openrouter.py`)

Before sending frames, look the model up in the public `GET /videos/models` (shape seen
2026-11-28: `{"data": [{"id", "supported_frame_images": ["first_frame", "last_frame"] | null,
"generate_audio": bool, …}]}`), once per process. A list without `"last_frame"` → send the
first frame only. Unknown model, `null`, or a failed lookup → send both, as today. The
dry-run fake answers this GET with a small fixed list that includes one start-only id, so
practice mode never reaches the network.

## Frontend

- Recipe form: a small new `VoiceStyle.svelte` (PipelineForm is 370 lines): a "Choose who
  speaks" switch (off: "Videos speak as before"). On, "Who speaks?" —
  "A narrator" (shows Name and "How they sound") or "The characters, like a scene from a
  show" (help: with this recipe's characters their looks and voice words are used, otherwise
  each video invents its cast; Google only for characters, as today).
- Video page (`VideoPlan.svelte`): the cast with their voices; each scene's lines; "Narrated
  by Nova" for narrator lines (today's "Narrated by" for a character speaker stays). Only
  while voices come from Google: otherwise the Settings narrator voice speaks, so the label
  would name someone who is not speaking (planner's call after the builder check).
- `VoicePart.svelte` copy: in "the characters" recipes the clip speaks in a voice built from
  these words; the made voice is used only for narration.
- `types.ts` for the new fields. `help_articles.json`: a "Narrator or characters" article and
  the "Character voices" article updated.

## Tests (few, behavioural, no network)

- Recipe POST/PATCH round-trips the three fields; an old database gets the columns and its
  recipes read as "legacy".
- "legacy": brief, clip prompts and review prompt equal today's for the same plan (pin them).
- Brief shows the "Who speaks" line per mode; characters-mode clamp clears narration and
  speaker, and nulls an unoffered `asset_id`; narrator-mode clamp clears cast and lines.
- Saved plan carries `narrator` only in narrator mode.
- Clip prompt: dialogue block with voices, asset `voice_prompt` preferred, no `voice.speak`
  call and no mix; no-lines characters scene; narrator line with name and voice; old plan
  without `narrator` keeps `Narration: "…"`. A frame picture's prompt carries an invented
  speaker's look; an offered speaker lands in `asset_ids` within the cap.
- Review prompt includes the lines.
- OpenRouter: start-only model → one `first_frame`; failed lookup → both frames.
- `tests/practice_server.py` scripted plan gains a cast and lines so the walk below shows them.

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md: tester `opus-xhigh` → coder
`wonder-full-max` → reviewer `sol62-xhigh`, one fix round, fresh workers per sprint, commit
locally `V<n>: <what>`, never push. Muse's weekly limit resets 2026-11-30: if the coder opens
on "Usage limit reached", use `opus-max` and record it (P1 precedent). Contract first: check
the interfaces above against the code and write them under "Manager decisions" before the
tester starts.

- **V1 backend**: `models.py, db.py, presets.py, agents/planner.py, agents/reviewer.py,
  clip_audio.py (new), pipeline.py (call sites only: clips and frames), providers/openrouter.py,
  providers/dry_run.py, tests/practice_server.py`, tests.
- **V2 frontend** after V1 is committed: `VoiceStyle.svelte` (new), `PipelineForm.svelte`,
  `VideoPlan.svelte`, `VoicePart.svelte`, `types.ts`, `help_articles.json`. The reviewer walks
  it on `PRACTICE_PORT=8486`: an existing recipe shows the switch off and makes a video as
  before; new recipe → switch on → "The characters" → practice video → the video page
  shows the cast and lines; switch to "A narrator", rename it → a new video says "Narrated
  by" the new name; a recipe with a made character in characters mode lists them in the cast.

No paid calls, no real provider calls. Finish: 10-line "Done" note here; in `REPORT.md`
mark the OpenRouter frame item and Sunra `Key` item as researched (live check still open);
report with "restart the app" (new recipe columns).

## Left to the builder

Exact wording of defaults, preset narrators and help text; where the catalog cache lives;
how the video page lays out the cast.

## Manager decisions
