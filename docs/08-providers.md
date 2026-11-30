# Feature: other media providers (OpenRouter, Sunra, OpenAI-compatible)

Choosing models is now the picker with live lists and prices, and OpenAI is its own provider: see `docs/15-model-picker.md`.

Owner's request (2026-11-26): "compatibility with openrouter, sunra ai, openai compatible
basically, for all media creations. However, when using openrouter/sunra as a content provider
then the character usage is blocked, for now it's only for google. I have no keys yet so mock
them such that they work functionally with dry runs, no creations this time." Asked what dry
run means: "end to end but nothing created since we can't be authenticated yet." On voice:
video models like Seedance put the voice in the clip themselves; and "even for narration type
videos, there are other tts models on other providers as well" — so speech gets a provider too.

API facts: `docs/research-providers.md` (2026-11-26). It wins over memory and over this doc.

## Intent

Clips, pictures and the narrator's voice can come from OpenRouter, Sunra or any
OpenAI-compatible server instead of only Google, chosen in Advanced settings. Until the owner has keys, every new provider is
proven **end to end in practice mode**: the real provider code builds the real requests, polls,
downloads and records, but a built-in fake answers instead of the network and hands back the
same free test clips and pictures practice mode makes today. When a key arrives and practice
is switched off, the same code makes real calls with no further change.

Goals: the providers selectable for clips, pictures and voice; a narrated video through a
non-Google speech model as a voice-over; a whole practice video through each provider;
characters and settings switched off while any media comes from a non-Google provider.
Non-goals: text agents on other providers (reversed 2026-11-30: the wording steps can run on
OpenRouter, see docs/14-agents-on-openrouter.md);
designed or cloned voices outside Google; per-model capability lists or model pickers; a
per-recipe narrator voice (one in Settings; per recipe when someone needs two); any real call. Anti-goals: anything that could spend money or reach
the network in practice mode; a provider plug-in framework.

## Approaches (picked: A)

- **A. One small file per provider, plain `httpx`** (picked). The three APIs share no shape
  (OpenRouter JSON + async video job; Sunra queue for everything, picture inputs must be
  uploaded URLs; OpenAI JSON, no video). `httpx` is already installed; dry runs swap in an
  `httpx.MockTransport`. Each file reads on its own.
- B. One "OpenAI-compatible" file with OpenRouter and Sunra as presets — rejected: Sunra is
  queue-based and OpenRouter's `/images` and `/videos` differ from OpenAI's; it would be
  special cases under one name.
- C. Official SDKs (`openai`, `sunra-client`) — rejected: new dependencies for a few HTTP
  calls, and the fakes would have to go through each SDK's hooks.

## Settings

- New `Settings` columns (added by `db.init_db` like earlier ones): `video_provider`
  (`google|openrouter|sunra`), `image_provider` and `voice_provider`
  (`google|openrouter|sunra|openai`), all default `google`, and `narrator_voice` (a preset
  voice name, default `Kore`). OpenAI has no video (Sora shut down 2026-09-24), so
  `video_provider=openai` is a 422. The existing `video_model` / `image_model` / `voice_model`
  hold the model id for whichever provider is chosen.
- Advanced settings: a provider select above each of the video, picture and voice model boxes,
  and a "Narrator voice" box under the voice one while its provider is not Google. Changing a
  provider fills its model box (and the narrator voice) with that provider's defaults (below).
  Saving still refuses a model id with no entry in `costs.PRICES` (today's 422 and help text);
  using another model means adding its price line first. `# ponytail:` no check that an id
  belongs to its provider; a wrong one fails at the provider with its own message. Under them, one line while any is not Google: "Characters
  and settings only work when clips, pictures and voices all come from Google."
- Default ids when switching:

| Provider | Video | Pictures | Voice model | Narrator voice |
|---|---|---|---|---|
| openrouter | `google/gemini-omni-1.2-flash` | `google/gemini-nano-banana-2.1` | `google/gemini-3.8-flash-tts` | `Kore` |
| sunra | `google/gemini-omni-1.2-flash` | `google/gemini-nano-banana-2.1` | `google/gemini-3.8-flash-tts` | `Kore` |
| openai | — | `gpt-image-2.6-sunburst` | `gpt-4o-mini-tts` | `alloy` |

  OpenAI's speech models shut down 2027-01-06 with no `/audio/speech` successor (research §C3);
  the settings help text says so.

- Paste keys in Settings → API keys or set them in the repo-root `.env`:
  `OPENROUTER_API_KEY`, `SUNRA_API_KEY`, `OPENAI_API_KEY`. `Config` holds them as
  `SecretStr`, and Settings shows only whether each is saved. `OPENAI_BASE_URL` is the
  editable server address (default `https://api.openai.com/v1`). Saving in Settings writes
  the same file and takes effect without restarting. See docs/10-api-keys.md.

## Code

```
backend/app/providers/
  openrouter.py      clip(), image(), speech()    research §A1–A3
  sunra.py           clip(), image(), speech()    research §B1–B3
  openai_compat.py   image(), speech()            research §C1–C3
  dry_run.py         the fake: one httpx.MockTransport handler per provider
```

- `media.generate_clip` / `generate_image` keep their signatures and stay the only entry
  points. Each picks by `settings.video_provider` / `image_provider`: `google` is today's code
  untouched (practice mode still the instant ffmpeg file); anything else goes to the provider
  file, which receives the same inputs (prompt, seconds, resolution, frames, labelled
  references) and returns a `MediaResult`. `voice.speak` does the same by `voice_provider`
  (`voice_id` is then the narrator voice name); `create_voice` / `delete_voice` stay Google
  only (characters). The rule in the architecture doc becomes:
  `media.py`/`voice.py` own `google.genai`; `providers/` owns the other media HTTP calls.
- Each provider function takes an `httpx.AsyncClient` built by one small helper that decides
  real vs dry run: **practice mode on → always the dry-run transport and the placeholder key
  `dry-run`, whatever `.env` holds** (no path in practice mode may reach the network).
  Practice off and no key → fail before any call, e.g. "No OpenRouter key was found. Add it
  in Settings, under API keys, or turn practice mode on to try it for free." Practice off
  with a key → real.
- What each provider sends (field names exactly as research; marked guesses stay guesses):
  - **OpenRouter clip**: `POST /videos` with `model, prompt, duration, resolution,
    aspect_ratio:"9:16", generate_audio:true`; frames as `frame_images` (`first_frame` /
    `last_frame`, PNG data URLs); without frames the references go in `input_references`.
    Poll `polling_url` until `completed|failed|cancelled|expired`; download `unsigned_urls[0]`
    with the key. **Picture**: `POST /images` with `aspect_ratio:"9:16", resolution:"1K"`,
    references as `input_references` data URLs; answer `data[0].b64_json`.
  - **Sunra**: every input picture is uploaded first (`/v1/storage/upload/initiate` → PUT →
    `file_url`) because bodies are capped at 100 KiB. Clip with a start frame →
    `{model}/image-to-video` (`image`, `last_image`, `aspect_ratio`, `duration`,
    `resolution`); without → `{model}/reference-to-video` (`image_urls`, max 6). Picture with
    references → `{model}/image-editing` (`images`, `aspect_ratio`, `resolution`); without →
    `{model}/text-to-image` (same fields minus `images`; schema UNCONFIRMED). Speech →
    `{model}/text-to-speech` (`text`, `voice`); answer `audio.url`, a WAV. Submit, poll
    `status` until `COMPLETED`, fetch the result, download its file URL. Auth header
    `Authorization: Key …` (documented form). Field names follow the Gemini model schemas;
    other Sunra models with other names are out of scope (`# ponytail:` comment says so).
  - **OpenAI picture**: no references → `POST /images/generations` with `size:"1152x2048"`;
    references → `POST /images/edits` with JSON `images:[{image_url: data URL}]`. Answer
    `data[0].b64_json`. Pictures normalised to PNG by the existing `_to_png`.
  - **OpenRouter speech**: `POST /audio/speech` with `model, input, voice,
    response_format:"wav"` (WAV is Gemini TTS only there); the body is the WAV.
  - **OpenAI speech**: `POST /audio/speech` with `model, input, voice, response_format:"wav"`;
    the body is the WAV. Every provider's speech goes through the existing `wav_seconds` check.
- Errors become one plain sentence (401/403 key, 402/412 credit, 429 busy, failed job with
  the provider's message). A job the provider finished but whose download fails raises the
  existing `PaidButNotDelivered`, as for Google.
- **Money.** `MediaResult` gains `cost_usd: float | None`; `costs.record` gains a matching
  override used when present. OpenRouter's `usage.cost` and Sunra's `units` (USD for these
  Gemini models) fill it; OpenAI pictures and all OpenRouter/OpenAI speech (no cost in the
  answer) use the table. `PRICES` gains the default ids above so the up-front budget check
  works: the `google/…` ids priced as their Google twins, `gpt-image-2.6-sunburst` and
  `gpt-4o-mini-tts` at figures the P1 tester or coder reads off OpenAI's public pricing page
  (no key needed) and writes under "Manager decisions" with the date; if the page cannot be
  read, a deliberately high guess marked UNCONFIRMED, so the ledger never understates.
- **The fake (`dry_run.py`).** Lives in the app because practice mode uses it at run time, and
  tests reuse it. Per provider it answers the documented paths and shapes: check the auth
  header, the method and path, and the fields we rely on (model present, `9:16`, duration a
  whole number of seconds in 3–15, frame/reference entry shapes, Sunra bodies under 100 KiB);
  anything wrong → the provider's error shape with a message that says what was wrong, so a
  code mistake shows up as a failed practice video, not a silent pass. Video jobs answer
  "in progress" once, then done, so the poll loop really runs; the poll wait is skipped in
  dry runs so a practice video is no slower. Returned files are the existing practice clip /
  picture and the practice tone WAV for speech (move `_practice_clip` / `_practice_image` /
`_practice_tone` to a small shared file if importing them
  from `media.py` would loop). Cost reported by the fake is ignored: practice is recorded free,
  as today.

## Narration with a non-Google voice

In `pipeline._generate`, a scene with narration while `voice_provider` is not Google is
spoken by the narrator: `voice.speak(narration, settings.narrator_voice, …)`, its cost
recorded first, the clip told "No narration and no dialogue: natural sound and music only.",
then the line mixed over the clip with `stitch.mix_voice` — exactly the A3 character
voice-over path, with the narrator in the speaker's place (reason line "voice-over by the
narrator"). With `voice_provider=google` nothing changes: characters' voices as today, else the
clip speaks the line itself. The up-front budget estimate counts the narrator's speech the
same way the A3 path does (if A3 reserves nothing, a flat few cents per line, builder's call).

## Characters and settings: Google only

One function, `assets.characters_allowed(settings)`: true only when all three providers are
`google`. When false:
- `assets.offered_assets` returns nothing, so the planner sees no cast (its brief is exactly
  the no-assets brief); narration is spoken by the narrator (above) or, if voice is still
  Google, by the clip itself.
- `pipeline._scene_assets` returns nothing, so videos planned before the switch don't send
  faces or pictures either.
- `POST /assets/{id}/make/{aspect}` → 409 "Characters and settings only work with Google for
  now. Switch clips, pictures and voices back to Google in Advanced settings to make them." Create,
  edit and delete still work; nothing is deleted.
- Recipe page: the characters and settings section shows that sentence (with a link to
  settings) instead of the add buttons and Make screens; existing cards stay, greyed.
  The frontend decides from `GET /settings` with one pure helper mirroring the backend rule.

Start and end frames ("Smooth scenes") keep working: frame pictures come from the picture
provider, and both OpenRouter and Sunra take first and last frames. Sunra caps a clip with a
last frame at 10 s, which smooth scenes already do.

## Status panel

One extra check per non-Google provider in use: key found → "OpenRouter key found (not
checked)"; missing → the sentence above, `ok:false` only when practice mode is off. No call
is made to check a key.

## Tests (no network, ever)

Backend, through public functions and routes, using the real `dry_run` transport:
- Each provider × kind in practice mode returns PNG / MP4 / WAV bytes, and the captured requests
  match the research shapes (path, auth, `9:16`, duration, frames as first/last, references,
  Sunra uploads before submit). Polling sees at least one non-terminal answer.
- Practice mode with a key present still uses the fake (the transport records every request;
  none leaves).
- Practice off, no key → the plain Settings sentence; with a key, a transport fake standing in
  for the provider: failed job → plain error; finished job whose download fails →
  `PaidButNotDelivered`; reported cost recorded via the override.
- `video_provider=openai` → 422. Characters: blocked → make 409, planner offered none,
  `_scene_assets` none; Google → unchanged (existing tests stay green).
- A whole practice video through `pipeline.advance` with `video_provider=sunra`,
  `image_provider=openrouter`, `voice_provider=openai`, smooth scenes on: planned, thumbnail,
  frames, narrated clips (speech then mix, clip prompt says no narration), stitched, cost
  events at $0 including `voice`.

Frontend (vitest + `pnpm check`): the provider select fills the default model; the blocked
helper; the recipe section shows the notice when blocked.

## Docs to touch

`docs/02-architecture.md` (Settings fields, SDK rule, Media section: providers + dry run),
`AGENTS.md` one line: read `docs/research-providers.md` before touching `providers/`,
`help_articles.json` one short article ("Using OpenRouter, Sunra or OpenAI").

## Left to the builder

Helper names and where the real-vs-dry-run choice lives; poll interval and time limit (Google
waits up to 10 minutes); exact error sentences beyond those above; how the fake is organised
inside `dry_run.py`; whether `providers/` files share a tiny `_data_url()`.

## Execution — for the manager

Same loop and workers as `docs/03-execution.md` and CLAUDE.md (tester `opus-xhigh` → coder
`wonder-full-max` → reviewer `sol62-xhigh`, one fix round, fresh workers per sprint, commit
locally `P<n>: <what>`, never push). Decide, record decisions under "Manager decisions" here.
Before testers start, check the interfaces above against the code and write them under
"Manager decisions" (contract first).

- **P1 backend**: `config.py, models.py, db.py, costs.py, media.py, voice.py, providers/*,
  assets.py, pipeline.py (`_scene_assets`, the narration branch, the estimate),
  api/assets.py, api/settings.py, api/status.py`, docs above, tests. `pipeline.py` is already
  731 lines: put the new narration helper outside `_generate`, don't grow it inline.
- **P2 frontend** after P1 is committed: settings page, recipe page section,
  `help_articles.json`. The reviewer walks it on `PRACTICE_PORT=8486 uv run python
  tests/practice_server.py`: switch clips to Sunra, pictures to OpenRouter and voice to
  OpenAI → recipe shows the notice → make a practice video → it finishes with clips, frames
  and the narrator's tone over each narrated clip; switch back to Google → characters return.

No paid calls, no real provider calls. Finish: 10-line "Done" note here, then report with
"restart the app" (new columns and settings fields).

## Manager decisions

### P1 — written before the tester starts (tester and coder build against this)

**Entry points do not change.** `media.generate_clip`, `media.generate_image` and `voice.speak`
keep their signatures and pick by `settings.video_provider` / `image_provider` /
`voice_provider`. `google` runs today's code byte for byte (practice: the instant ffmpeg file).
`media.MediaResult` and `media.PaidButNotDelivered` stay importable from `media` (pipeline and
existing tests use them); no import cycle, however the coder breaks it. The free stand-in makers
(`_practice_clip`, `_practice_image`, `_practice_tone`) move to a new `app/practice.py`, so the
dry run can use them without importing `media` or `voice`.

**Settings** (`models.Settings` + `db._NEW_COLUMNS`): `video_provider`, `image_provider`,
`voice_provider` (str, default `"google"`) and `narrator_voice` (str, default `"Kore"`).
`PUT /settings` validates with `Literal`s: video `google|openrouter|sunra`, picture and voice
`google|openrouter|sunra|openai`; anything else is a 422 (FastAPI's validation answer is fine:
the UI never offers it). `narrator_voice` cannot be emptied (`min_length=1`). The model check
is unchanged: every saved model id needs a `costs.PRICES` entry.

**Config**: `openrouter_api_key`, `sunra_api_key`, `openai_api_key` (`SecretStr`, default empty;
env `OPENROUTER_API_KEY` / `SUNRA_API_KEY` / `OPENAI_API_KEY`) and `openai_base_url` (str,
default `https://api.openai.com/v1`, env `OPENAI_BASE_URL`). Field names work as kwargs, like
`gemini_api_key`. Tests: `conftest.make_config` sets the three keys to `""` unless a test passes
one, so a developer's shell variables never reach a test.

**Provider files** (`app/providers/`). Each function takes a ready `httpx.AsyncClient` first:
base URL and auth header already set (practice: the dry-run transport and the key `dry-run`).
API paths are relative to the base; URLs the provider hands back (OpenRouter `polling_url`,
`unsigned_urls[0]`; Sunra `upload_url`, `status_url`, `response_url`, file `url`) are used as
given through the same client.

```python
# openrouter.py and sunra.py; openai_compat.py has image() and speech() only
async def clip(http: httpx.AsyncClient, prompt: str, seconds: int, *, model: str,
               resolution: str, frames: Sequence[bytes] = (),
               references: Sequence[tuple[str, bytes]] = ()) -> MediaResult
async def image(http: httpx.AsyncClient, prompt: str, *, model: str,
                references: Sequence[bytes] = ()) -> MediaResult
async def speech(http: httpx.AsyncClient, text: str, *, model: str, voice: str) -> MediaResult
```

| Provider | Base URL | Auth header |
|---|---|---|
| openrouter | `https://openrouter.ai/api/v1` (`/videos`, `/images`, `/audio/speech`) | `Bearer <key>` |
| sunra | `https://api.sunra.ai` (`/v1/queue/{model}/{endpoint}`, `/v1/queue/requests/{id}/status`, `/v1/queue/requests/{id}`, `/v1/storage/upload/initiate`) | `Key <key>` |
| openai | `config.openai_base_url` (`/images/generations`, `/images/edits`, `/audio/speech`) | `Bearer <key>` |

- The key goes only to the provider's API: Sunra's upload `PUT` and every Sunra file download
  carry **no** `Authorization` header (the fake refuses them if they do).
- Bodies and answers exactly as the "What each provider sends" list above and research §A–C.
  With frames a clip sends frames only (OpenRouter ignores references when frames are sent;
  Sunra's `image-to-video` has no reference field). Without frames it sends the references
  (Sunra at most 6) and the prompt names them like the Google call ("Reference pictures, in
  order: 1. …"). The prompt sent always contains the clip prompt unchanged.
- OpenRouter writes our `4k` as `4K` and documents no `360p`: a 360p recipe fails there with a
  plain sentence (in practice too). Sunra Omni takes `360p|720p|1080p|4k` as they are.
- `MediaResult` per kind: clip `units=seconds, video_seconds`; picture `1, images`; speech
  `audio_seconds`. `media.generate_image` runs every provider picture through `_to_png`;
  `voice.speak` runs every provider WAV through `wav_seconds` (≤ 0 → today's error) and returns
  those seconds as `units`.
- Errors are one plain sentence: 401/403 points to Settings → API keys, 402/412 says the account
  is out of credit, 429 says the provider is busy, a failed job includes the provider's own
  message. A finished job (OpenRouter `completed`, Sunra `COMPLETED` with success) whose file
  download fails raises `PaidButNotDelivered` (any kind; the pipeline records it for clips, as
  today — pictures and speech are cents and propagate as a plain failure).

**Real vs dry run** (one small helper, name and home the coder's): practice on → always
`httpx.AsyncClient(transport=dry_run.transport(provider), …)` with the key `dry-run`, whatever
`.env` holds. Practice off and no key → `RuntimeError` before any request: "No OpenRouter key
was found. Add it in Settings, under API keys, or turn practice mode on to try it for free."
The message names the selected provider. Practice off with a key →
a real client. The helper calls `dry_run.transport(...)` **through the module at call time**, so a
test can wrap it to record requests.

**The fake** (`providers/dry_run.py`): `transport(provider: "openrouter"|"sunra"|"openai") ->
httpx.MockTransport`, fresh job state per call. It checks the auth header, method and path, and
the fields we rely on (model, prompt/input/text present; `9:16`; duration a whole number 3–15,
and ≤ 10 with a Sunra `last_image`; resolution in the provider's documented set; frame and
reference entry shapes; Sunra file fields are `file_url`s it handed out, so uploads came first;
Sunra JSON under 100 KiB; OpenAI `size` `1152x2048`; speech `response_format` `wav`, voice
present). Anything wrong → HTTP 400 in that provider's error shape, with a message naming what
was wrong. Every Sunra job and every OpenRouter video answers "in progress" once, then done,
so the poll loop really runs; no real waiting in a dry run (mechanism the coder's). Files:
the practice clip (the requested duration), picture, and a tone of `words / 2.5` seconds. ffmpeg
work stays off the event loop (`asyncio.to_thread`, as today).

**Money.** `MediaResult` gains `cost_usd: float | None = None`; `PaidButNotDelivered(message, *,
input_tokens=0, cost_usd=None)` carries one too. `costs.record(..., cost_usd: float | None =
None)`: `free` → 0; else a given `cost_usd` is the event's cost as is (the table is not asked);
else the table. Every `record` of a `MediaResult` (or of a `PaidButNotDelivered`) passes its
`cost_usd`. Reported cost: OpenRouter `usage.cost`, Sunra `units` (USD for these Gemini models;
`# ponytail:` other Sunra models out of scope); otherwise `None`. `PRICES` gains
`google/gemini-omni-1.2-flash`, `google/gemini-nano-banana-2.1`, `google/gemini-3.8-flash-tts`
(each priced as its Google twin), `gpt-image-2.6-sunburst` (`per_image`) and `gpt-4o-mini-tts`
(`input_per_1m` + `audio_output_per_1m` at the app's 25 audio tokens/s, rounded so the ledger
never understates). The coder reads the two OpenAI figures off OpenAI's public pricing page and
reports them with the date; unreadable → a deliberately high guess marked UNCONFIRMED.

**Characters.** `assets.characters_allowed(settings) -> bool`: true only when all three
providers are `google`. When false: the planner is offered nothing (its prompt is exactly the
no-assets prompt); `_scene_assets` returns nothing (thumbnail, frames and clips get no asset
pictures, no "In this scene" line); a planned `speaker_id` is ignored. `POST
/assets/{id}/make/{aspect}` → 409 "Characters and settings only work with Google for now. Switch
clips, pictures and voices back to Google in Advanced settings to make them." — checked after
the 404s, before `check_makeable`. Create, edit and delete still work. `offered_assets` and
`_scene_assets` may take `settings` instead of `practice_mode` (their callers adapt).

**Narration** (one helper outside `_generate`, which shrinks: the A3 speaker block moves into
it unchanged). Narrated scene, `voice_provider != "google"` → `voice.speak(narration,
settings.narrator_voice, …)`, recorded first (stage `voice`, model `settings.voice_model`,
reason "Clip {n} of {m} — voice-over by the narrator"), the clip prompt gets "No narration and no
dialogue: natural sound and music only.", the WAV is mixed with `stitch.mix_voice` exactly as A3.
`voice_provider == "google"`: today's behaviour (characters blocked → plain `Narration: "…"`).
Budget: `_generate` adds `costs.SPEECH_RESERVE_USD = 0.02` per missing clip whose line the
narrator will speak (not in practice); `_plan` and `/costs/estimate` unchanged (K1 precedent).

**Status.** After the `gemini` check, one check per distinct non-Google provider in use, named
`openrouter` / `sunra` / `openai`: key found → ok, "OpenRouter key found (not checked)"; missing
→ the no-key sentence above, `ok` = practice mode on. No request is made.

**Also in P1:** `httpx` moves into `[project] dependencies` (already installed with google-genai,
same version; app code imports it now). `tests/practice_server.py` needs no change (its wrappers
force practice on, and the dispatch is inside media/voice) — the coder checks it still starts.
Docs: `02-architecture.md` (Settings fields, SDK rule, Media: providers and dry run), one line
in `AGENTS.md`. `help_articles.json` is P2's.
- P1 tester's choices, adopted (the coder builds to them): the real client is a plain
  `httpx.AsyncClient` on httpx's default transport (real-mode tests patch
  `httpx.AsyncHTTPTransport.handle_async_request`); the poll loop waits with `asyncio.sleep`
  called through the module; provider refusals are `RuntimeError` with one line; pictures go out
  as `data:image/png;base64,…`; picture prompts are sent unchanged (no reference naming, as
  Google's picture call); OpenRouter's 360p refusal names "360p". Tests:
  `tests/test_providers.py` (provider files and the fake), `tests/test_providers_app.py`
  (settings, status, characters, whole practice video, ledger, narrator reserve).
- Coder swap: the Muse coder (`wonder-full-max`) stopped at once on its weekly usage limit
  (resets 2026-11-30 04:00), before touching a file. P1's coder is `opus-max` instead (P2 too
  while Muse is out); the reviewer stays Codex `sol62-xhigh`, so review stays independent of the
  coder's model.

### P1 — after the code and the review
- OpenAI prices, read 2026-11-27 from developers.openai.com/api/docs/pricing and the image
  guide's cost calculator: `gpt-image-2.6-sunburst` $30 / 1M image-output tokens, $8 / 1M
  input; at 1152x2048 a picture is 1,413 output tokens at `high` ($0.0424) and 5,650 at `max`
  ($0.1695). `quality: auto` may pick `max`, so OpenAI pictures send `quality: "high"` and the
  table charges $0.0424 per picture plus the answer's input tokens. `gpt-4o-mini-tts` $0.60 / 1M
  text in, $12 / 1M audio out; OpenAI counts 20 audio tokens a second, our 25 overstates by a
  quarter, never under.
- `MediaResult` and `PaidButNotDelivered` live in `providers/__init__.py` with the client
  helper; `media` re-exports both, so the pipeline and old tests are unchanged.
- A finished job is paid from the moment the provider says so: a failed result lookup, decode
  or download after that is `PaidButNotDelivered`. A job still running at the time limit is too
  (table price), so a job that finishes after we stop waiting is in the ledger.
- A URL the provider hands back is fetched with the key only on the API's own origin; anything
  else is refused before a request. Sunra's upload and file URLs never carry the key.
- Practice-mode `PaidButNotDelivered` (the fake's ffmpeg failing) is recorded free, like all
  practice media.
- Review findings declined: practice mode still runs the Gemini text agents and the free key
  check, and deleting an asset still deletes its Google voice — by design (architecture,
  "Media and practice mode"); "no network in practice" in this doc means no provider media
  request. Frames and thumbnails drawn before a provider switch are this video's own pictures,
  not asset pictures, so a retry may still send them. Speech fallback pricing ignores the line's
  text side (about 1/50 of the audio cost); the first real bill per provider checks it. A test's
  stray request is already refused by conftest's network guard. Test helpers stay where they
  are (the test_voiceover pattern).
- `dry_run.py` is about 360 lines, one file as the contract named it. `pipeline.py` is 760
  lines (731): `_generate` shrank from 228 to 195 lines through `_narration()`.

### P2 — written before the tester starts (tester and coder build against this)

The server side is P1's, as committed: `GET /settings` returns `video_provider`,
`image_provider`, `voice_provider` (`google|openrouter|sunra|openai`; video never `openai`) and
`narrator_voice`; `PUT /settings` takes them; `GET /status` adds checks named `openrouter`,
`sunra`, `openai`; making an asset while blocked is a 409 with the sentence above. No backend
change in P2 except `help_articles.json`.

**`frontend/src/lib/providers.ts` — the contract.** Plain data + pure functions, no Svelte.

```ts
export type MediaKind = 'video' | 'image' | 'voice';
export type Provider = 'google' | 'openrouter' | 'sunra' | 'openai';
export const PROVIDER_LABELS: Record<Provider, string>; // Google, OpenRouter, Sunra, "OpenAI or compatible"
export function providerChoices(kind: MediaKind): Provider[]; // in that order; video has no openai
export function switchProvider(kind: MediaKind, provider: Provider): Partial<Settings>;
export function charactersAllowed(
	settings: Pick<Settings, 'video_provider' | 'image_provider' | 'voice_provider'>
): boolean; // true only when all three are 'google' (mirrors assets.characters_allowed)
```

- `switchProvider` returns the fields to assign: video → `{video_provider, video_model}`, image
  → `{image_provider, image_model}`, voice → `{voice_provider, voice_model, narrator_voice}`.
  Defaults: google `gemini-omni-1.2-flash` / `gemini-nano-banana-2.1` / `gemini-3.8-flash-tts`
  / `Kore` (today's); openrouter and sunra `google/gemini-omni-1.2-flash` /
  `google/gemini-nano-banana-2.1` / `google/gemini-3.8-flash-tts` / `Kore`; openai — /
  `gpt-image-2.6-sunburst` / `gpt-4o-mini-tts` / `alloy`.
- `types.ts` `Settings` gains the four fields; the settings save sends them.

**Settings page (Advanced).** Above each of the clip, picture and voice model boxes, a select
"Made by" with `providerChoices`; changing it assigns `switchProvider(...)` to the form (the
person can still edit the model box after). While the voice provider is not Google, a
"Narrator voice" box under the voice model. While any of the three is not Google, one line under
them: "Characters and settings only work when clips, pictures and voices all come from Google."
Help in Advanced points to Settings → API keys, including the OpenAI-compatible server
address. Practice mode tries any of these media providers free, with no key. OpenAI makes no videos;
OpenAI's speech models stop working on 6 January 2027 and OpenAI names no replacement for them.
The page is already 293 lines: the three media rows, the narrator box and the line move into one
component bound to the form (e.g. `MediaChoices.svelte`), so the page does not grow.

**Recipe page.** It also loads `GET /settings` and passes `blocked = !charactersAllowed(...)`
to `CharactersAndSettings`. Blocked: the section shows "Characters and settings only work with
Google for now." and a link "Switch clips, pictures and voices back to Google in Advanced
settings" that lands on Settings with Advanced settings open and highlighted
(`/settings?highlight=advanced-settings`; the page opens the `<details>` for that highlight).
No add buttons; existing cards stay, greyed, their names not links, "Used in new videos"
disabled. Not blocked: exactly today's section. The asset pages themselves are unchanged (Make
answers the 409 sentence if someone gets there).

**Small text changes.** `SystemChecks` labels: `openrouter` "OpenRouter key", `sunra` "Sunra
key", `openai` "OpenAI key". `STAGE_WHY.voice`: "A character or the narrator speaking the
narration over the clip. A few cents a line, with practice mode off." `help_articles.json`:
one short article `other-providers`, "Using OpenRouter, Sunra or OpenAI" (where to switch, keys
in Settings → API keys, practice is free and creates nothing real, characters need Google for all three, the
narrator voice, OpenAI has no video and its voices end 2027-01-06, an unknown model name is
refused until its price is added), `show_me` → `/settings`, highlight `advanced-settings`;
`advanced-settings`, `characters-and-settings` and `character-voices` get a sentence each only
where they would now be wrong.

**Tests** (vitest, pure): `providers.test.ts` — each kind × provider fills the right model (voice
also the narrator voice); video offers no OpenAI; `charactersAllowed` false when any one of the
three is not Google. The section's notice and the settings rows are checked in the reviewer's
walk (W1 precedent: component state is not in the pure tests).

**The walk** (reviewer, Chrome, `PRACTICE_PORT=8486 uv run python tests/practice_server.py`
after `pnpm build`; the owner's app on 8484 is never touched): (1) all Google: make a recipe from
a preset, add a character with a practice appearance; (2) Settings → Advanced: clips Sunra,
pictures OpenRouter, voice OpenAI → the boxes fill, Narrator voice `alloy` shows, the line
shows; save, reload, still there; (3) home: the three key checks show; (4) recipe: the notice,
the link lands on Advanced open, no add buttons, the card greyed; (5) make a practice video → it
reaches "Needs you" with clips, start and end pictures, and the narrator's tone over each
narrated clip ("voice-over by the narrator" cost lines at $0); (6) pick OpenAI for pictures,
then Google again before saving → the box is back to `gemini-nano-banana-2.1`; (7) all back to
Google and save → the line and narrator box go, the recipe shows the add buttons and the card
as before.
- P2 tester's choices, adopted: `switchProvider` returns exactly the listed fields (extra keys
  fail, so a switch never touches another kind's fields); `switchProvider('video', 'openai')`
  is not specified (never offered); labels are checked in the walk.

### P2 — after the code and the review
- The review's Chrome walk on 8486 passed steps 1–7 and 9 (practice video through Sunra,
  OpenRouter and OpenAI reached "Needs you" with clips, start and end pictures and a narrator
  tone over each narrated clip at $0; back to Google restored everything); "Show me" while
  already on Settings left Advanced closed. Fixed: the shared highlight opens the `<details>`
  it points into, and every link to the provider rows targets `media-choices`.
- Advanced settings open with the provider rows ("Who makes the clips, pictures and voices");
  the exact-name advice stays with the text-model rows. The model labels became "Making the
  pictures" and "Making voices" (they are no longer only the thumbnail or character voices).
- Status, wording only (the one backend change besides help): a missing provider key while
  practice mode is on says practice needs no key, so a green "Working" never sits beside "turn
  practice mode on".
- Blocked recipe section: the notice replaces the intro, cards read "Not used for now", the
  switch is disabled and keeps its value. The recipe page reads `/settings` once on entry,
  outside its 5 s poll; if that fails the section shows as not blocked (Make still answers the
  409 sentence).
- Declined review finding: `charactersAllowed` reads a missing provider field as Google, so the
  new page on a not-yet-restarted server shows no false block.

## Done (2026-11-27)
- Works in tests and practice mode: clips from Google, OpenRouter or Sunra; pictures and voices
  also from OpenAI or a compatible server (Advanced settings). A non-Google voice narrates over a
  silent clip; characters and settings pause (greyed, Make refused) while anything is not Google.
- Practice runs each provider's real request code against the built-in fake: no key, nothing
  leaves the laptop. Practice off without a key stops first and points to Settings → API keys.
- Ledger: reported costs as is, else the table; undelivered finished or timed-out jobs count as paid.
- Gates: backend 131 passed (19 new), `pnpm check` 0 errors, vitest 65 (22 new), build ok. Reviews:
  P1 3 fixed / 5 declined, P2 6 / 1; Chrome walk passed. No paid or provider calls; coders were Opus.
- UNCONFIRMED until each provider's first real call: `REPORT.md`, "Open items".
- Restart the app (new Settings columns); until then 8484 shows provider choices that are not kept.
