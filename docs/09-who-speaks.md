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

Contract checked against the code on 2026-11-28 (manager t8g). Tester and coder build to this;
where it differs from the sections above, this wins.

**Process.** Baseline before V1: 131 backend tests pass. The Muse coder (`wonder-full-max`) stopped at once on "Usage limit reached" (resets 2026-11-30 04:00), so V1's coder runs on `opus-max`, and so will V2's; the reviewer stays Codex `sol62-xhigh`, independent of the coder's model (P1 precedent). The V1 tester's open point: a blank line before the characters closing paragraph is the coder's choice (the tests accept either).

**M1 — Recipe fields** (`models.PipelineBase`, after `keyframes`; `db._NEW_COLUMNS["pipeline"]`):
```python
voice_style: Literal["legacy", "narrator", "characters"] = Field(default="legacy", sa_type=String)
narrator_name: str = "Nova"
narrator_voice_prompt: str = "a warm, clear female voice, friendly and calm, at a steady pace"
```
```
"voice_style": "VARCHAR NOT NULL DEFAULT 'legacy'",
"narrator_name": "VARCHAR NOT NULL DEFAULT 'Nova'",
"narrator_voice_prompt": "VARCHAR NOT NULL DEFAULT 'a warm, clear female voice, friendly and calm, at a steady pace'",
```
No apostrophe in the default ("female", not "woman's"), so the SQL default needs no escaping.
Edits are `PUT /api/pipelines/{id}` (a full edit; the doc's "PATCH" means this route); an unknown
`voice_style` is a 422. Presets: Educational, Animals, Motivation and Facts get `"narrator"` with
their own non-empty `narrator_name` and `narrator_voice_prompt` (builder's words, all different);
Comedy gets `"characters"` and keeps the default narrator fields. `helper.suggest` returns
`PipelineBase`, so a suggested recipe may fill the new fields too; its instructions stay as they are.

**M2 — Planner shapes** (`agents/planner.py`):
```python
class CastMember(BaseModel):
    name: str
    voice: str = ""
    look: str = ""
    asset_id: int | None = None

class Line(BaseModel):
    speaker: str
    how: str = ""   # how it is said: "warmly", "in a whisper"
    text: str

Scene.lines: list[Line] = Field(default_factory=list)       # last field of Scene
VideoPlan.cast: list[CastMember] = Field(default_factory=list)  # last field of VideoPlan
```
`plan_video(session, video, config) -> tuple[VideoPlan, dict]`. The dict is "who speaks" for the
saved plan, from the planner's own recipe snapshot: `{"voice_style": <mode>}` plus, in "narrator"
mode only, `"narrator": {"name": <narrator_name stripped, or "Nova" when blank>, "voice":
<narrator_voice_prompt stripped>}`. `pipeline._plan` (its only caller) saves
`video.plan = {**plan.model_dump(), **voice}` — a third, two-line touch in pipeline.py. Saved shape
the web app reads: every scene has `lines: [{speaker, how, text}]`, the plan has
`cast: [{name, voice, look, asset_id}]`, `voice_style`, and `narrator: {name, voice}` in narrator
mode only. A plan without `voice_style` is "legacy".

**M3 — Brief** (`brief_prompt`, same signature; the mode is `pipeline.voice_style`):
- "legacy": byte for byte today's, with or without assets (existing pins keep passing).
- "narrator": one line right after `Art style: …`:
  `Who speaks: a narrator, Nova (a warm, clear female voice, friendly and calm, at a steady pace)`
  (the saved narrator's name and voice; blank voice → `Who speaks: a narrator, Nova`). Nothing
  else changes: the asset list keeps "Voice: yes" and the speaker_id rule (A1/A3 still apply).
- "characters": right after `Art style: …`:
  `Who speaks: the characters, like a scene from a show; no narrator`. Asset lines drop
  ` Voice: yes`; the asset rule line becomes exactly
  `Per scene, list in asset_ids the numbers shown in it (at most 2 characters and 1 setting); leave it empty when no asset fits. Assets are optional — never force them in.`
  The brief ends (after the scene-count and frames paragraphs) with exactly:
  ```
  The characters speak on screen, each in their own voice, like a scene from a show. List the cast once: a character from the list above by its name and asset_id; anyone you invent with a name, a look and a voice, each a short phrase. Give each scene its lines in order: the speaker (a cast name, exactly as in the cast), how it is said (a word or two, such as "warmly" or "in a whisper") and the words. At most 3 speakers per scene, and at most 2 of the recipe's characters speak or appear in one scene. All of a scene's lines together keep to about two words per second of the scene, or they will be cut off. A scene may have no lines. Leave narration and speaker_id empty. In the thumbnail prompt, describe invented people with their cast look words.
  ```
  The agent's `instructions` do not change in any mode.

**M4 — Clamps** (in `plan_video`, by the snapshot's mode):
- "legacy" and "narrator": `cast = []` and every `lines = []`; today's clamps unchanged.
- "characters": every `narration = ""` and `speaker_id = None`. A cast `asset_id` that is not an
  offered character becomes `None`. A cast member who is an offered character takes that asset's
  exact name, and every line whose `speaker` was the old name names the asset instead (exact
  string match), so cast, lines and the clip's "In this scene" agree. Per scene, the offered
  characters who speak in it (in order of their first line) go first in `asset_ids`, then the
  scene's other ids; then today's cap applies (unknown ids out, no duplicates, first 2 characters,
  first 1 setting). A speaker who still does not fit keeps their lines. Lines are never dropped.

**M5 — `app/clip_audio.py`** (new; `pipeline._narration` moves here):
- `async def scene_audio(session, video, config, settings, *, plan: dict, scene: dict, label: str)
  -> tuple[MediaResult | None, str]`, one-line call in `_generate` where `_narration` was.
- `def invented_people(plan: dict, scene: dict) -> list[str]`: each cast member with
  `asset_id` None who has a line in this scene, in order of first line: `Mira (a girl of about
  ten in a red raincoat)`, or `Mira` when `look` is blank.
- `def said_line(line: dict) -> str`: `Mira says warmly: "We found it."`; blank `how` →
  `Mira says: "We found it."`. One rendering, used by clips and the reviewer (`how` is a manner
  phrase, so "says <how>" always reads; the doc's `Arun whispers` becomes `Arun says in a whisper`).

`scene_audio` branches, first match wins:
1. Scene has lines → `(None, "\n\n" + block)`, no `voice.speak`, no mix:
   ```
   Dialogue, spoken on screen, in this order:
   Mira says warmly: "We found it."
   Arun says: "Let's go."
   Voices: Mira — a bright, quick voice. Arun — a slow, deep voice.
   No narrator and no voice-over.
   ```
   Voices: each distinct speaker once, in order of first line, `{name} — {voice}.` joined by a
   space. The voice is the asset's current `voice_prompt` when the speaker's cast member has an
   `asset_id` naming an existing character asset while `assets.characters_allowed(settings)` and
   that prompt is not blank; else the cast `voice`. Voice words are stripped of spaces and one
   trailing "."; blank → that speaker is left out; nobody left → no Voices line. A speaker missing
   from the cast is still spoken, with no voice words.
2. No lines and `plan.get("voice_style") == "characters"` →
   `(None, "\n\nNo dialogue in this scene: natural sound and music only.")`. (The mode, not "plan
   has a cast": a characters video whose planner invented nobody must not get a narrator either.)
3. Otherwise today's `_narration`, unchanged, except its plain no-speaker line when the plan has
   `narrator`: `\n\nNarration, spoken by Nova (a warm, …): "…"` (blank voice →
   `Narration, spoken by Nova: "…"`). No `narrator` → `\n\nNarration: "…"` as today.

"In this scene:" in `_generate` = today's character assets (`Name (role)`) + `invented_people`,
shown when non-empty. `_draw_frames`' "In this picture:" = today's asset names +
`invented_people` for that scene, shown when non-empty. A legacy plan has no cast and no lines, so
its clip and frame prompts stay byte for byte today's.

**M6 — Reviewer** (`review_prompt`), only when `plan.get("voice_style")` is "narrator" or
"characters": under each clip's line, one line per thing said, indented two spaces —
`  Says: "<narration>"` for narration, `  ` + `said_line(line)` for each line — and after the last
line (`Use the clip index above when naming a bad clip.`) one more line, exactly:
`A better prompt describes only what is seen: the spoken lines are added to it separately, so leave them out.`
"legacy": unchanged.

**M7 — OpenRouter frames.** Only for a clip with two frames: `GET /videos/models` on the client
(the public catalog, shape above). The model's `supported_frame_images` is a list without
`"last_frame"` → `frame_images` carries the first frame only. Unknown model, `null`, or any failure
(transport error, non-2xx, unexpected JSON) → both frames, as today. A real catalog is kept for the
process in a module-level `openrouter._catalog` (None = not fetched; tests reset it) after the
first successful answer; a failure is not kept (the next clip asks again); a dry-run answer is
never kept, so practice can never poison a real run (detect the dry client as `providers.pause`
does; a shared `providers.is_dry_run(http)` used by both is fine — `providers/__init__.py` is in
scope for that). The dry-run fake answers `GET https://openrouter.ai/api/v1/videos/models` with
`{"data": [...]}` holding at least `google/gemini-omni-1.2-flash` and `google/veo-3.1-fast`
(`["first_frame", "last_frame"]`, `generate_audio: true`) and `runway/gen-4.5` (`["first_frame"]`,
`generate_audio: false`), and its submit refuses a `last_frame` for a model it lists as start-only.

**M8 — Practice server.** `tests/practice_server.py`'s scripted plan gains
`cast: [{"name": "Mira", "voice": "a bright, quick girl's voice", "look": "a girl of about ten in a red raincoat", "asset_id": 1}, {"name": "Professor Paws", "voice": "a slow, deep, kindly voice", "look": "a grey cat in round glasses and a bow tie", "asset_id": None}]`
(builder may reword) and lines in scenes 0 and 1, none in scene 2, keeping its narration and
speaker_id, so each mode's clamp shows its own result: a characters recipe whose first made
character is asset 1 lists that character (renamed by M4) in the cast.

**M9 — Tests (V1).** New `backend/tests/test_who_speaks.py` (OpenRouter cases may go in
`tests/test_providers.py`), behavioural, through `pipeline.advance`, the HTTP routes and the
public functions named above; reuse `tests/fakes.py` and the helpers in `test_engine.py`,
`test_assets.py`, `test_keyframes.py`, `test_voiceover.py`, `test_providers.py`.

**V1 review (sol62-xhigh), 6 findings.** Taken: practice always asks the dry-run catalog, so a
warm real catalog cannot change a practice run (#1); an empty or non-list `data` counts as a
failed lookup and is not kept (#2, minimal: no per-row checks); the brief moves to
`agents/brief.py` (`clip_range`, `clip_count_for`, the narrator helper, the brief strings and
`brief_prompt`) so `planner.py` is back near 250 lines, importers updated, no re-export shims
(#5); the old-database check lives once, in `test_api.py` (#6). Declined: re-aligning names when
a character is renamed between planning and a Retry (#3: rare, and the fix spreads a name map over
four call sites; the saved plan keeps the names it was planned with) and adding a continuing
scene's speakers to the shared end picture (#4: that picture names scene i's people, the same rule
K1 uses for assets). The coder of V1 was ended by mistake after its report and resumed from its
own session (`claude --resume`) for the fix round, so the fix round kept its context.

**V2 — the web app** (contract checked against `frontend/` on 2026-11-28, after V1 was committed as `a381922`; V1 added `agents/brief.py` and `clip_audio.py` to the module list in `02-architecture.md`).

Scope: the doc's list plus three files the code needs. `frontend/src/lib/voiceStyle.ts` (new:
defaults and pure helpers), `frontend/src/lib/voiceStyle.test.ts` (tester),
`src/lib/components/VoiceStyle.svelte` (new), `PipelineForm.svelte`, `VideoPlan.svelte`,
`VoicePart.svelte`, `src/lib/types.ts`, `src/routes/pipelines/new/+page.svelte` (the blank form,
presets and suggestions), `src/routes/pipelines/[id]/+page.svelte` (`inputOf` builds the form field
by field: without the three new fields every save would turn a recipe back to legacy),
`src/routes/videos/[id]/+page.svelte` (loads `/api/settings` for the "Narrated by" rule), and
`backend/app/help_articles.json`.

**V2-1 — `types.ts`.**
```ts
export type VoiceStyle = 'legacy' | 'narrator' | 'characters';
// PipelineInput gains:
voice_style: VoiceStyle;
narrator_name: string;
narrator_voice_prompt: string;
export interface CastMember { name?: string; voice?: string; look?: string; asset_id?: number | null }
export interface SpokenLine { speaker?: string; how?: string; text?: string }
// VideoPlan gains: cast?: CastMember[]; voice_style?: VoiceStyle; narrator?: { name?: string; voice?: string };
// each VideoPlan scene gains: lines?: SpokenLine[];
```

**V2-2 — `src/lib/voiceStyle.ts`** (pure; the vitest file tests these):
- `VOICE_DEFAULTS = { voice_style: 'legacy', narrator_name: 'Nova', narrator_voice_prompt: 'a warm, clear female voice, friendly and calm, at a steady pace' }`
  — the server's defaults (M1), in one place for the browser.
- `withVoiceStyle<T extends object>(input: T)` → `input` with each of the three fields that is
  missing (`undefined` or `null`) filled from `VOICE_DEFAULTS`; given values are kept, blank
  strings included. Used for the blank form, presets, suggestions and `inputOf` (an app not
  restarted since V1 answers without the fields).
- `saidLine(line: SpokenLine): string` → `Mira says warmly: “We found it.”`; blank `how` →
  `Mira says: “We found it.”` (curly quotes, like today's `Says: “…”`).
- `castList(plan: VideoPlan, assets: Asset[]): { name: string; voice: string; look: string; yours: boolean }[]`
  — one entry per cast member, in plan order. `yours` when `asset_id` names a character in
  `assets` (the recipe's). `voice` = that character's `voice_prompt` when not blank, else the cast
  `voice` (what M5 tells the clip). `look` = the cast `look`, or `''` when `yours`.
- `narratedBy(scene, plan: VideoPlan, assets: Asset[], voicesFromGoogle: boolean): string` — the
  asset's name when `scene.speaker_id` names one in `assets` (today's rule, unchanged); else, when
  the scene has narration, `plan.narrator?.name` is set and `voicesFromGoogle`, that name; else `''`.

**V2-3 — `VoiceStyle.svelte`** (prop: `bind:value`, the form's `PipelineInput`), placed in
`PipelineForm` right after "How should it look?" (the brief's order):
- A `Field` labelled "Choose who speaks" (`id="field-voice-style"`, the help article's "Show me" target) with checkbox `id="input-voice-style"`, checked when
  `voice_style !== 'legacy'`; on → `'narrator'`, off → `'legacy'`. Off note: "Videos speak as before."
- On: "Who speaks?" with two radio buttons, "A narrator" (`narrator`) and "The characters, like a
  scene from a show" (`characters`).
  - "A narrator": `Field` "Narrator's name" (`id="input-narrator-name"`, `required`) and `Field`
    "How they sound" (`id="input-narrator-voice"`, textarea). Help says the same words go with
    every clip so the voice stays the same, though nothing can promise it.
  - "The characters": a short note — several people talk on screen, each in their own voice; with
    this recipe's characters their looks and voice words are used, otherwise each video makes up
    its own cast; characters work with Google only, as today.
- Hidden narrator fields keep their values, so switching back and forth never loses a name.

**V2-4 — `VideoPlan.svelte`** (new prop `voicesFromGoogle = false`): when `castList` is not empty,
an `h3` "Who speaks" before "Scenes", one item per member: the name in bold, ` — <voice>` when
set, ` (<look>)` when set, and ` · your character` when `yours`. In each scene, after the existing
lines, one muted line per spoken line: `saidLine(line)`. "Narrated by" comes from `narratedBy`.

**V2-5 — video page:** loads `/api/settings` once beside the recipe; `voicesFromGoogle =
(settings.voice_provider ?? 'google') === 'google'`; a failed load leaves it false (no label
rather than a wrong one).

**V2-6 — `VoicePart.svelte`:** copy only, no new prop: after "A voice of their own for speaking the
narration over the pictures, like a storyteller." add one sentence saying that in a recipe where
the characters speak, the clip makes the voice on screen from these words, and this made voice is
used only for narration.

**V2-7 — help:** new article `narrator-or-characters`, "Narrator or characters", pages
`/pipelines/new`, `/pipelines/[id]`, `/videos/[id]`, the existing shape (`id`, `title`, `body`,
`pages`, `keywords`, `show_me` = `{"href": "/pipelines/new", "highlight": "field-voice-style"}`) and any rule in `backend/tests/test_help.py`: the switch (off =
as before), a narrator's name and how they sound, the characters mode, the invented cast, Google
only for characters, a steady voice is likely but not promised, free in practice mode. Update
`character-voices` (in a characters recipe the voice words make the on-screen voice; the made
voice is for narration) and `video-plan` (the cast and the lines).

**V2-8 — tests and gates:** `voiceStyle.test.ts` (vitest, pure logic): `withVoiceStyle`, `saidLine`,
`castList`, `narratedBy`. Gates: `cd frontend && pnpm check && pnpm build && pnpm test`;
`cd backend && uv run pytest -q` (help articles).

**V2-9 — walk** (reviewer, Chrome, on the practice server the manager runs at 8486; coders
self-check on 8487): the paths listed in "Execution — for the manager".

**V2 review (sol62-xhigh, Chrome walk on 8486), 5 findings, all taken.** All five walk paths
passed (old recipe stays legacy through an edit; characters video lists Mira and Professor Paws
with their lines; renamed narrator "Sage" names every narrated scene; a first made character
replaces Mira as "your character" with its own voice words; Comedy and Educational presets; the
help "Show me" pulses the switch). Taken, copy and types only: the voice step says its words are
kept only when the voice is made, and that a practice remake matters for narration only (#1); the
narrator help says the named narrator is the default but a character with a made voice may narrate
a scene (#2); the video-plan article separates the cast list from "Narrated by" (#3); the preset
quick-save summary names who speaks (#4); `withVoiceStyle` is typed without casts (#5). Also the
coder's own find: the missing space in "Scene 1(9 seconds)". Coder for V2 ran on `opus-max`.

## Done (2026-11-29, manager t8g)

1. Shipped: V1 backend `a381922`, V2 web app `3a9a60d`, local commits only. Tests: backend 131 → 149, frontend 65 → 74; all gates green.
2. Every existing recipe, and a new blank one, is "legacy": brief, clip, frame and review prompts byte for byte as before (pinned by tests).
3. Presets switch it on: Educational Theo, Animals Poppy, Motivation Sage, Facts Juno (narrators with their own voice words); Comedy uses the characters.
4. Characters mode: the plan carries a cast and per-scene lines; code writes the dialogue block and the same voice words into every clip; no speech call, no mix. A made character's current voice words win.
5. Owner may not expect: the planner's name for one of your characters is replaced by the character's own name; lines read "Mira says warmly: …" (manner phrase, not a verb); a narrator recipe still lets a character with a made voice narrate a scene (A3).
6. "Narrated by <narrator>" shows only while voices come from Google; otherwise the Settings voice speaks.
7. OpenRouter start-frame-only models now get the first frame only (public catalog, real answer kept per process; practice uses the fake's list).
8. Walk on the practice server passed all five paths (legacy, characters, renamed narrator, first made character, presets and help).
9. Not live-checked: whether Omni (or any provider) keeps a voice across clips, speaks every line, or lip-syncs; the real catalog lookup. Declined: names re-aligned after a rename before Retry; a continuing scene's speakers on the shared frame.
10. Coders ran on `opus-max` (Muse weekly limit until 2026-11-30); reviewers on `sol62-xhigh`. Restart the app: the recipe table has three new columns.

