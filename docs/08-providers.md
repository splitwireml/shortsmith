# Feature: other media providers (OpenRouter, Sunra, OpenAI-compatible)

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
Non-goals: text agents on other providers (the reviewer watches the video; Gemini only);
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

- Keys in the repo-root `.env`, read by `Config` as `SecretStr` like the Gemini key:
  `OPENROUTER_API_KEY`, `SUNRA_API_KEY`, `OPENAI_API_KEY`, plus `OPENAI_BASE_URL` (plain
  string, default `https://api.openai.com/v1`) so any OpenAI-compatible server works. No key
  or URL in the UI. Nobody opens `.env`.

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
  Practice off and no key → fail before any call with a plain sentence naming the `.env`
  line to add, e.g. "No OpenRouter key was found. Add OPENROUTER_API_KEY to the .env file and
  restart, or turn practice mode on to try it for free." Practice off with a key → real.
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
- Practice off, no key → the plain `.env` sentence; with a key, a transport fake standing in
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
