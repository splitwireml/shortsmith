# Feature: reusable assets per recipe — characters (with voices) and settings

Owner's request (2026-11-24): "Reusable assets per recipe — Characters, using genai sdk."
A recipe can have assets; that is the hierarchy. The recipe's config includes its nested asset
descriptions and their Google id (or whatever the SDK's convention is). The asset creator is a
new part of the app: define role, characteristics and so on, and run each aspect on its own —
appearance, style, voice — before it becomes a usable character. Images only, except voices.
An environment / atmosphere is not a Google concept, but for us it is an asset too: an image
used as a reference. Assets are optional for making a video. Cost tracking must include asset
costs and their part in clip calls.

API facts for everything below are in `docs/research.md` §8. Read it; do not write these calls
from memory.

## Words

| Code | UI | Meaning |
|---|---|---|
| `Asset` kind `character` | **Character** | Name, role, characteristics; aspects: appearance (picture), style (picture), voice (Google designed voice). |
| `Asset` kind `environment` | **Setting** | Name, description; one aspect: appearance (picture), shown in the UI as "Look". |
| aspect | — | One separately made part of an asset. `appearance`, `style`, `voice`. Each has its own prompt and its own Make / Make again button, and each costs money on its own. |

UI section title on the recipe page: **"Characters and settings"**. Never say "asset" in the UI.

## How the Google conventions shape this (decided)

- **Voices have a real Google id.** `client.voices.create(store=True, voice={"type": "prompted", …})`
  returns a persistent `voice_…` id (1-year TTL, 200 per project) plus a WAV sample. We store the
  id on the asset and the sample locally.
- **Pictures have no lasting Google id.** Files API uploads expire after 48 h, so images live in
  our storage and are sent inline (base64) on each call, exactly like the thumbnail today. Our
  storage key is the image's id.
- **Omni takes no audio input** ("Uploading audio inputs or audio references is unsupported").
  So a character's voice reaches a video as a **voice-over**: the narration line is spoken by
  the TTS model with the character's `voice_id` and mixed over the clip with ffmpeg, and the
  clip prompt tells Omni not to speak (sprint A3). It is a voice-over, not lip-synced dialogue.
- **Omni reference limit:** ≤6 images per call, ≤3 per character, ≤2 characters. So a scene uses
  at most **2 characters + 1 setting**; refs per clip = 2×(appearance, style) + 1 setting
  + the thumbnail = 6 at most.

## Data

New table **Asset**: `id, created_at, pipeline_id (FK), kind ("character"|"environment"),
name, role="", description="", appearance_prompt="", appearance_key: str|None,
style_prompt="", style_key: str|None, voice_prompt="", voice_gender="" ("" | "female" | "male"),
voice_language="en-US", voice_id: str|None, voice_sample_key: str|None, active=True`.

- **Ready** = `appearance_key` is set (same rule for both kinds). Style and voice are optional.
- Only **ready and active** assets of the recipe are offered to the planner.
- Storage keys: `assets/{asset_id}/appearance.png`, `style.png`, `voice.wav`. Made in practice
  mode → `appearance-practice.png`, `style-practice.png`, `voice-practice.wav`, and the voice id is
  `practice-voice-{asset_id}`. **In real mode, practice pictures and practice voices are treated
  as not made** (never sent to Google). Practice mode may use either. This mirrors the
  `practice-` YouTube id rule: one naming rule, no extra columns.
- Making an aspect again overwrites its file (and practice/real swaps the key). Making the voice
  again creates a new Google voice and deletes the old one (best effort, never fails the request).
- Settings gains `voice_model = "gemini-3.8-flash-tts"` (add the column in `db.init_db` like the
  others). `Stage` gains `assets` and `voice`. `UnitKind` gains `audio_seconds`.
- Retention never deletes anything under `assets/`. Deleting an asset deletes its files and its
  Google voice (best effort). A deleted recipe's assets just stay (recipe rows are soft-deleted).

## Recipe config includes its assets

`GET /pipelines/{id}` returns the recipe fields **plus `assets: [Asset, …]`** (all of the
recipe's assets, every field above — voice ids are not secrets). That is the "nested config".

```
POST   /pipelines/{id}/assets        {kind, name, role?, description?, appearance_prompt?,
                                      style_prompt?, voice_prompt?, voice_gender?, voice_language?}  → Asset (201)
PUT    /assets/{id}                  same fields + active → Asset   (kind cannot change)
DELETE /assets/{id}                  → 204
POST   /assets/{id}/make/{aspect}    aspect ∈ appearance | style | voice → Asset
```

- `make` runs one paid call synchronously and returns the updated asset. Errors are 409 with one
  plain sentence: setting + style/voice ("A setting has only a look."), empty prompt for that
  aspect ("Describe the voice first."), over budget (the `BudgetExceeded` sentence; nothing
  spent, nothing stored), Google refused (plain message). 404 for unknown ids / deleted recipe.
- Budget: `costs.check_budget(session, None, upcoming_usd=…)` (monthly cap only; no video).
  Upcoming = one image price, or `TEXT_RESERVE_USD` for a voice.

## Making each aspect (`app/assets.py`, one small module; routes in `app/api/assets.py`)

- **appearance (character):** one image, references none. Prompt built from the recipe's art
  style + name, role, characteristics + `appearance_prompt`: a full-body character picture on a
  plain background, facing the camera.
- **style (character):** one image, with the appearance picture as a reference when it exists,
  so it is the same character: their outfit and styling from `style_prompt`, same art style.
- **appearance (setting):** one image: the place and its atmosphere from `appearance_prompt` +
  description, art style, **no people**, vertical.
- **voice:** `voices.create` with `display_name` = asset name, `language_code` =
  `voice_language`, `gender` only when set, `prompted.input` = `voice_prompt`. Store id + sample.
- All pictures 9:16, 1K, through one function `media.generate_image(prompt, *, references=(),
  settings, config)` — the thumbnail call becomes this function (rename; the thumbnail is now
  one of two users). Practice: coloured PNG, $0.
- Voice calls live in a new `app/voice.py` (`create_voice`, `delete_voice`, `speak`) — the second
  file allowed to import `google.genai`. Update the SDK rule in `docs/02-architecture.md`.
  Practice: `create_voice` returns `practice-voice-{id}` + a 2 s tone WAV made by ffmpeg;
  `delete_voice` on a practice id does nothing.

## Costs

- Every aspect make is a `CostEvent` with `stage=assets`, `pipeline_id` = the recipe, no video,
  reason like "Character Mira — appearance picture" / "Setting Old library — look picture" /
  "Character Mira — voice". So asset spend shows on the costs page by stage and by recipe.
- **Assets inside clips:** reference pictures are input tokens on the clip call. `generate_clip`
  returns the call's real input tokens (`interaction.usage.total_input_tokens`, research §3) in
  `MediaResult.input_tokens` (0 in practice); `_generate` passes them to `costs.record`, and the
  reason says how many reference pictures were used ("Clip 2 of 4 — 10 s of video, 4 reference
  pictures"). Same for the thumbnail call.
- Voice-over lines (A3): `stage=voice`, the video set, priced as audio seconds.
- Prices (`costs.PRICES`): `gemini-3.8-flash-tts`: `input_per_1m 1.00`, `audio_output_per_1m 18.00`
  (the 2027-01-01 rate from day one, like Argon), 25 audio tokens per second. A designed voice is
  recorded as the sample's seconds at that rate — **billing of `voices.create` is UNCONFIRMED**;
  say so in a `ponytail:` comment.
- Estimates on the recipe form are unchanged (references and voice-over are cents).

## Planner (V2 stays: assets are part of the recipe brief)

- `Scene` gains `asset_ids: list[int] = []` and `speaker_id: int | None = None`.
- With no usable assets, the prompt is **byte-for-byte what it is today**. Otherwise one extra
  section after "Extra notes":
  ```
  Characters and settings you can use (refer to them by number):
  - [3] Mira — character. Role: narrator fox. Kind, curious, a little clumsy. Voice: yes
  - [5] Old library — setting. Dusty shelves, warm lamp light.
  ```
  and the instructions say: per scene, list the numbers shown in it (at most 2 characters and 1
  setting); set `speaker_id` to the character who speaks that scene's narration, only one marked
  "Voice: yes"; leave both empty when no asset fits. Assets are optional — never force them in.
- After the call, clamp like the clip seconds: drop unknown / not offered ids, keep the first 2
  characters and the first setting, `speaker_id` → None unless it is an offered character with a
  usable voice. "Usable" follows the practice rule above for the current mode.

## Generating (`pipeline._generate`)

- Look up the scene by clip index (as narration already is) → its `asset_ids` → current Asset
  rows. Deleted or no-longer-usable assets are skipped silently.
- References for a clip, in this order: each character's appearance then style (if usable), the
  setting's look, then the thumbnail. Never more than 6. A scene with no assets gets only the
  thumbnail — exactly today's call.
- `media.generate_clip(prompt, seconds, *, references: list[tuple[str, bytes]], …)` where the str
  is a plain label. It builds the text part as: "Reference pictures, in order: 1. Mira — how she
  looks. 2. Mira — her outfit and style. 3. The setting: Old library. 4. This video's thumbnail,
  for the overall look." then the prompt (research: describe each input's role in plain words).
  The prompt also gets "In this scene: Mira (narrator fox)."
- The thumbnail call gets the appearance pictures of the characters and the setting the plan
  uses (first scene's first, ≤6 in total).
- **A1 only (before A3):** if the scene has a `speaker_id`, the narration line becomes
  `Narration, spoken by Mira (<voice_prompt>): "…"` — Omni's own audio, steered by the description.

## Voice-over (sprint A3)

When the scene's speaker has a usable voice and the scene has narration:
1. `voice.speak(narration, voice_id, settings, config) -> MediaResult` (WAV bytes, units = seconds,
   `audio_seconds`). Made **before** the clip, so a speech failure never wastes a paid clip.
   Practice: an ffmpeg tone WAV of about words ÷ 2.5 seconds.
2. The clip prompt has no narration line; it ends with "No narration and no dialogue: natural
   sound and music only."
3. After the clip arrives: `stitch.mix_voice(clip_path, wav_path, out_path)` — ffmpeg, clip audio
   at about 30 %, voice at full, output as long as the clip, video stream copied. Store the
   mixed file at the clip key, then record both cost events (voice then video) as today's
   checkpoint does. `# ponytail:` if the mix itself fails after a paid clip, the video fails
   and Retry will not redo the voice for a clip already saved — ffmpeg on our own files.
4. A clip remade by the reviewer goes through the same path (speech made again: cents).
Speaker without a usable voice → the A1 behaviour.

## Frontend

- **Recipe page** (`/pipelines/[id]`): a "Characters and settings" section: a card per asset
  (small picture or a "No picture yet" box, name, role, state, "Used in new videos" on/off), and
  two buttons "Add a character" / "Add a setting". Short line under the title: "Optional. Videos
  can show these characters and places, and a character can narrate in their own voice."
- **Asset editor** (`/pipelines/[id]/assets/new?kind=…` and `/pipelines/[id]/assets/[assetId]`):
  the text fields (name, role, characteristics / description), then one card per aspect:
  prompt box + **Make** (**Make again** once made) + the result (picture, or an `<audio controls>`
  for the voice sample) + the price hint ("about $0.03" / "a few cents"; "free in practice mode").
  Each aspect is made on its own, with its own spinner. Saving the text and making an aspect are
  separate actions; Make saves pending text first. A state line: "Not ready — make the
  appearance first" / "Ready" / "Practice picture — make it again with practice mode off to use
  it in real videos". Voice card has a gender select (Not set / Female / Male) and a language
  select (English US / UK / Australia / India, Spanish, French, German, Hindi, Portuguese — codes
  like `en-US`). Delete with `confirm()`.
- **Video page** scene list: "With: Mira, Old library" and "Narrated by Mira" when the plan says
  so (names from the recipe's assets; an id no longer there shows nothing).
- **Costs page:** stage labels "Characters and settings" (`assets`) and "Voice-over" (`voice`)
  wherever stage names are mapped.
- One pure helper in `frontend/src/lib/assets.ts`: `assetState(asset, practiceMode)` →
  `'not-ready' | 'practice-only' | 'ready'` (+ vitest). Types in `types.ts`.
- Help articles (`backend/app/help_articles.json`): "Characters and settings" and "Character
  voices" (keywords: character, setting, place, voice, narrator, cast, reference).

## Tests (few, behavioural, no network)

Backend, `backend/tests/test_assets.py` (+ `test_voiceover.py` in A3):
- create character + setting; `GET /pipelines/{id}` nests both; PUT; DELETE removes files and
  calls `delete_voice`; unknown id 404.
- make appearance in practice → `-practice` key on disk, $0 `assets` event with the recipe and
  no video. Practice off (media/voice functions monkeypatched): priced event; over budget → 409,
  no file, no event. Setting + `style`/`voice` → 409. Empty prompt → 409.
- make style passes the appearance picture as a reference. Make voice stores id + sample; making
  it again deletes the old id.
- planner: no assets → prompt identical to before; inactive / not-ready assets not listed; clamp
  drops unknown ids, trims to 2 characters + 1 setting, clears an unusable speaker.
- generate (practice, fake planner output): references in the documented order, ≤6, labels in
  the text; real mode (media faked) skips practice pictures; a scene without assets gets only the
  thumbnail; the clip cost event carries the input tokens the fake returned.
- retention by age and by size never touches `assets/`.
- A3: narrated scene with a voiced speaker → `speak` called with the line and voice id, prompt has
  no `Narration` line, the stored clip has an audio stream as long as the clip (real ffmpeg,
  practice), a `voice` cost event on the video; remade clip speaks again; `speak` failure → video
  failed, no clip call made; unvoiced speaker → A1 behaviour.
Frontend: `assets.test.ts` for `assetState`.

## Out of scope (say so if asked)
Uploading your own pictures or recording your own voice (Google supports voice replication —
add when wanted); lip-synced on-screen dialogue (Omni has no audio input); sharing assets
between recipes; AI "describe it in a sentence" for characters; amortising asset cost into a
per-video figure (it is on the recipe instead).

## Execution — for the manager

Same loop, workers and `hc` notes as `docs/03-execution.md` (tester `opus-xhigh` → coder
`wonder-full-max` → reviewer `sol62-xhigh`, one fix round, fresh workers per sprint, you run the
tests and commit locally `A<n>: <what>`, never push). The owner is away: decide, write the
decision under "Manager decisions" at the end of this file, move on.

Order: **A1 and A2 at the same time → A3.** A1 touches only `backend/`; A2 only `frontend/` and
`backend/app/help_articles.json`, built against the API in this document.

- **A1 — Assets backend.** `models.py, db.py, costs.py, media.py, voice.py (new), assets.py
  (new), api/assets.py (new), api/pipelines.py, main.py, agents/planner.py, pipeline.py,
  retention.py (only if a test shows assets at risk)`, `docs/02-architecture.md` (data model, SDK
  rule, layout, API list — short edits). Tests: the backend list above except the A3 items.
- **A2 — Assets frontend.** Everything under "Frontend" plus the help articles. Gate: `pnpm check
  && pnpm build` and the vitest. Reviewer also walks it in practice mode once A1 is committed:
  recipe → add a character → make appearance, style, voice → add a setting → make a video →
  scenes show the names. Report anything confusing to a non-technical person.
- **A3 — Voice-over.** `voice.py` (`speak`), `stitch.py` (`mix_voice`), `pipeline.py`. Tests: the
  A3 items.

Money: **no paid calls in this feature.** Everything new is checked against the installed SDK
source and research §8, and with practice mode. The owner makes the first real character.

Finish: append a 10-line "Done" note here (what works, what is UNCONFIRMED until the first real
use, decisions), then `hc send t5d "<5 lines>"`. Say the running app needs a restart (new tables,
new API fields; `pnpm build` swaps the page at once). Message `t5d` earlier only if the feature
is impossible as specified.

## Manager decisions

### A1 — assets backend
- Renaming `generate_thumbnail` to `generate_image` touched the tests that patch it
  (`test_engine`, `test_media`, `test_publish_as_is`, `test_real_run`) and
  `tests/practice_server.py`, outside the A1 file list. `scripts/real_run.py` follows the
  `estimate_thumbnail_usd` → `estimate_image_usd` rename (it prices asset pictures too).
- `tests/test_real_run.py` no longer depends on port 8484: with the owner's app running there,
  4 tests failed ("appears to be running"). Its fixture stubs `_app_is_running` to False; the
  refusal test stubs it to True.
- `tests/practice_server.py` stubs the voice calls like the media calls and takes
  `PRACTICE_PORT` (default 8484), so a walk-through can run beside the owner's app.
- `voice_model` is editable through `PUT /settings` like the other models (same priced-model check).
- At render time, assets deleted or not ready in the current mode are skipped (pictures, cast
  names, speaker line). Switching "Used in new videos" off does not change a video already
  planned: it only decides what the planner is offered.
- Asset ids are never reused (`sqlite_autoincrement`), so a saved plan cannot point at a newer
  character after a delete.
- A clip paid for but never delivered also records its reference-picture input tokens.
- `TEXT_RESERVE_USD` moved to `costs.py` (assets and the pipeline both use it).
- Declined review finding: a lock so two Make clicks at the same moment cannot both pass the
  monthly budget check (one local user; cents).

### A2 — assets frontend
- `voice_model` has a field in Advanced settings ("Making character voices"), like the other models.
- `tests/practice_server.py` plans with ids 1 and 2 in its first scenes, so a walk-through shows
  "With: …" and "Narrated by …" (the first two characters or settings made on its fresh
  database; the planner's clamp drops ids that are not offered).
- "Used in new videos" lives only on the recipe card: the editor's copy announced a change
  before it was saved.
- Make checks its own prompt before saving anything, so a refused Make never leaves a draft.
- Voice languages and codes: English US / UK / Australia / India (`en-US`, `en-GB`, `en-AU`,
  `en-IN`), Spanish `es-ES`, French `fr-FR`, German `de-DE`, Hindi `hi-IN`, Portuguese `pt-BR`.
- A setting's two text boxes read "Where the story happens" (description) and "What the picture
  should show" (look prompt), so they do not ask for the same thing twice.
- A practice voice sample is labelled as a test tone, with the advice to make it again with
  practice mode off.
- `AssetEditor.svelte` is about 490 lines (picture and voice cards are already split out); left
  as one page of form bindings rather than split further.
- Declined review finding: replacing the whole-recipe refetch after a card's switch with an
  in-place row update (one local user; simpler as it is).

### A3 — voice-over
- A voice-over's cost is recorded as soon as the line is spoken, before the clip call, not at the
  clip's checkpoint: a clip that then fails still leaves the paid speech in the ledger, and Retry
  speaks and records again. If the mix fails after a paid clip, that clip's cost is recorded
  before the video fails (its key stays unset, so Retry makes it again).
- "Speaker without a usable voice → the A1 behaviour": a ready character without a usable voice
  (say, a practice voice in real mode) gets `Narration, spoken by Mira (<voice description>)`;
  a deleted or not-ready speaker gets the plain `Narration:` line.
- The mix lets the picture set the length (voice padded, `amix` longest, `-shortest`), so a
  clip whose own sound track is shorter than its picture does not cut the line early.
- `voice.speak` refuses an empty or unreadable WAV, so a bad answer fails before the clip is paid
  for; one `voice.wav_seconds` serves both the sample and the spoken line.
- `tests/test_assets.py`: the A1 voiced-speaker check now expects the voice-over prompt.
- Declined review finding: adding speech to the generation budget check (cents next to the
  clips' dollars).

## Done (2026-11-24)
- Works in tests and practice mode: characters and settings per recipe (appearance, style and
  look pictures; a Google designed voice), each part made on its own and recorded at stage
  `assets` under the recipe; the planner offers ready ones; clips get their pictures as named
  references (at most 6) with the call's input tokens on the cost event; a voiced narrator is a
  voice-over (stage `voice`) mixed over the clip; the recipe section, editor, scene names, costs
  labels, voice model setting and two help articles in the web app.
- Gates: backend 100 passed; frontend `pnpm check` 0 errors, `pnpm build` ok, vitest 29 passed.
  No paid or network calls were made.
- UNCONFIRMED until the owner makes the first real character: `voices.create` (shape from the
  installed SDK; whether it is billed — recorded as the sample's seconds), the speech call and
  its WAV, how Omni uses several labelled reference pictures, reference-picture token prices.
- Restart the app: new table, settings column and API fields. `pnpm build` already swapped the
  page, so until then the recipe page shows an empty "Characters and settings" that cannot save.
- Next clean-up if it grows: `pipeline.py` is about 570 lines (`_generate` now carries
  references and voice-over, with three similar video cost records).
