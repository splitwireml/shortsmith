# Architecture

A small Python launcher starts one server child. FastAPI in that child serves the JSON API
and the built SvelteKit app, runs the worker loop and checks for updates. SQLite for data,
a local folder for media. Requirement IDs (P1, V2, C3…) refer to `docs/01-product.md`.

## Stack

| Concern | Choice | Why |
|---|---|---|
| Language / tooling | Python 3.13, `uv` | Pin 3.13 in `pyproject.toml` (3.14 wheels are not universal yet). |
| API | FastAPI + uvicorn | — |
| Data | SQLite through SQLModel | Table classes double as API schemas. `create_all` at start-up; `db.init_db` adds the few columns added since v1. |
| Text agents | **Pydantic AI** | Planner, reviewer, analyst, helper, each on Google, OpenRouter, Sunra, OpenAI or your own server (the reviewer on Google or OpenRouter only; docs/15-model-picker.md). Typed outputs, built-in usage numbers, offline test models. |
| Video, image + voice generation | **google-genai**, only inside `media.py` and `voice.py`; OpenRouter, Sunra, OpenAI and your own server over plain `httpx`, only inside `providers/` | Pydantic AI does not generate video. Two files own the SDK; one folder owns the other providers. |
| Model lists | plain `httpx` inside `catalog/` | Each provider's own list, fetched by the server for the Settings picker (docs/15). Free GETs, cached an hour; the page never calls a provider. |
| Stitching | `ffmpeg` via `subprocess` | Already on the machine. |
| YouTube | `google-api-python-client`, `google-auth-oauthlib`, only inside `youtube.py` | — |
| Background work | A video worker and an update watcher started in FastAPI's lifespan | No Celery, no APScheduler. Video state lives in the database, so a laptop that sleeps simply resumes. |
| Frontend | SvelteKit (Svelte 5 runes, TypeScript), `adapter-static` SPA, plain CSS | No UI kit, no chart library — charts are hand-written SVG. |

The rule on SDKs: `agents/` is the only place that imports `pydantic_ai`; `media.py` and
`voice.py` the only places that import `google.genai`; `providers/` owns the other media HTTP
calls (OpenRouter, Sunra, OpenAI, your own server; docs/08-providers.md, docs/15-model-picker.md);
`catalog/` owns the model-list GETs behind the picker; `youtube.py` the only place
that imports Google API clients. Everything else is plain Python and is testable without a network.

## Layout

```
backend/
  pyproject.toml
  app/
    __main__.py        Launcher: builds on first start, runs and restarts the server child
    serve.py           Loopback uvicorn server child, exposes a graceful stop to the API
    updates.py         Git checks, fast-forward updates and rollback, standard library only
    main.py            FastAPI app, starts the worker and update watcher, mounts API + built frontend
    config.py          Paths and secrets from the repo-root .env, and atomic saves of keys and Google sign-in details
    db.py              Engine, session dependency, create_all
    models.py          SQLModel tables and the status / stage enums
    presets.py         The recipe presets (plain dicts)
    storage.py         Local media store with S3-style keys
    costs.py           Price table, record(), check_budget(), summary()
    media.py           generate_clip(), generate_image() — real and practice versions, any provider
    voice.py           create_voice(), delete_voice(), speak() — designed voices and speech, real and practice
    practice.py        The free stand-ins: coloured clip and picture, a tone for speech (ffmpeg)
    providers/         Media from other providers over httpx (docs/08-providers.md, docs/15)
      __init__.py      MediaResult, PaidButNotDelivered, client() (real or dry run), plain errors
      openrouter.py    clip(), image(), speech()
      sunra.py         clip(), image(), speech() — uploads pictures first
      openai_compat.py image(), speech() — OpenAI itself and any OpenAI-compatible server, no video
      dry_run.py       The fake each practice request is answered by
    catalog/           Model lists for the picker (docs/15-model-picker.md, "Model lists")
      __init__.py      list_models() and the per-app hour cache; a failure answers with a problem
      rows.py          The one row shape every list returns, and the shared price words
      google.py openai.py  Built-in tables (no price API to read); OpenAI's own list adds ids with a key
      openrouter.py sunra.py own_server.py  One plain reader per provider's live list
    assets.py          Making asset aspects; what counts as usable in each mode
    stitch.py          ffmpeg: join clips into one 1080×1920 MP4, mix_voice() a voice-over over one clip
    youtube.py         connect(), status(), upload(), fetch_stats()
    pipeline.py        One function per stage + advance(video)
    clip_audio.py      What each clip is told about speech: dialogue, named narrator, voice-over
    scheduler.py       The worker loop: what is due, do it
    retention.py       Clean-up by age and by size
    help_articles.json Help content (served to the UI, and the grounding for "ask")
    agents/
      base.py          build_model(role) on any of the five providers, run_agent() — the one path that records cost
      planner.py  reviewer.py  analyst.py  helper.py
      brief.py         What the planner is shown: the recipe brief, clip lengths and count
    api/
      pipelines.py assets.py videos.py media.py costs.py insights.py settings.py keys.py status.py system.py youtube.py help.py catalog.py
  tests/
frontend/              SvelteKit app (see "Frontend")
data/                  Created at runtime, git-ignored: app.db, media/, youtube_token.json
start.command          Double-click launcher for macOS
```

## Data model

All tables have `id` (int, primary key) and `created_at`.

- **Settings** (exactly one row): `monthly_budget_usd=30`, `per_video_cap_usd=6`,
  `retention_days=14`, `max_storage_gb=5`, `practice_mode=True`, `onboarding_done=False`, `auto_update=False`,
  and per wording role a provider, model and effort: `planner_provider/model/effort`,
  `reviewer_provider/model/effort`, `analyst_provider/model/effort`,
  `helper_provider/model/effort` (provider `google|openrouter|sunra|openai|openai_compatible`,
  the reviewer `google|openrouter` only, default `google`; docs/14, docs/15), `video_model`,
  `image_model`, `voice_model` (defaults below), and who makes the media:
  `video_provider` (`google|openrouter|sunra`), `image_provider` and `voice_provider`
  (all five), all `google` by default; the model fields hold that
  provider's id. `narrator_voice="Kore"` is the preset voice that speaks narration while
  voices are not Google's. Characters and settings work only while all three are `google`.
  `model_prices` (JSON, default `{}`) is the price store: `{model_id: {rates, name,
  price_text, source}}` for every model picked from a provider's list or priced by hand, a
  snapshot from when it was picked. `costs.PRICES` wins over it; a model in neither cannot
  be saved (OpenRouter wording steps excepted: their answers carry their cost).
- **Pipeline**: `name, niche, objective, audience, region_notes, genre, art_style,
  target_seconds, video_resolution="1080p", clip_seconds=15 (3-15), clip_buffer_pct=10 (0-20,
  each clip may be that % shorter or longer), keyframes=True ("Smooth scenes": a start and end
  picture per clip, so clips stop at 10 s), every_days, videos_per_run, approval_mode (manual|auto),
  auto_approve_score=8, visibility (private|unlisted|public), extra_notes, active,
  last_run_at`.
- **Asset**: `pipeline_id, kind (character|environment), name, role, description,
  appearance_prompt/key, style_prompt/key, voice_prompt, voice_gender, voice_language,
  voice_id, voice_sample_key, active` (docs/05-assets.md). Ready means an appearance
  picture; practice-made files and voices carry `practice` in their key/id and count
  as not made in real mode.
- **Video**: `pipeline_id, status, is_test, practice, title, plan (JSON), review (JSON),
  review_rounds, error, failed_status, youtube_id, published_at, rating (-1|0|1),
  media_deleted_at`. `practice` records that the media was made in practice mode.
- **Clip**: `video_id, index, prompt, seconds, storage_key (null until generated)`.
  To regenerate a clip, set `storage_key` to null; "generate" only makes clips without one.
  That single rule gives both V3 and V4.
- **Lesson**: `pipeline_id, video_id (optional origin), text, source (analytics|you), active`.
- **CostEvent**: `pipeline_id?, video_id?, stage, model, input_tokens, output_tokens,
  units, unit_kind (tokens|video_seconds|images|audio_seconds), cost_usd, reason`.
  Stages: `planning, video, thumbnail, frames, review, analytics, help, assets, voice`.
- **Snapshot**: `video_id, checkpoint_hours, views, likes, comments, avg_view_seconds?,
  avg_view_percent?, shares?, subscribers_gained?`.

### Default models

| Role | Model id | Effort |
|---|---|---|
| planner | `gemini-4-hydrogen` | high |
| reviewer | `gemini-4-argon` | high |
| analyst | `gemini-4-hydrogen` | medium |
| helper (help "ask", recipe suggestion) | `gemini-4-hydrogen` | low |
| video | `gemini-omni-1.2-flash` (size per recipe, default 1080p; 9:16) | — |
| thumbnail | `gemini-nano-banana-2.1` (the current Nano Banana 2 line; half the price of 2.0). `gemini-3-pro-image` = Nano Banana Pro, selectable under Settings → AI models | — |
| voice | `gemini-3.8-flash-tts` (designed voices and speech) | — |

Every other model is chosen in Settings → AI models from its provider's own list, with
its price (docs/15-model-picker.md); on OpenRouter a wording role takes any OpenRouter id,
maker first.

All six ids were confirmed on the owner's API key with a free metadata call. Exact call shapes, effort
parameter names, prices and limits are in `docs/research.md` — that file wins over anyone's
memory, including this document.

## The video state machine (`pipeline.py`)

`status` names the work that is due. `advance(video)` looks up the stage function for the
current status, runs it, and saves. The stage function returns the next status.

| Status | Stage function | Next |
|---|---|---|
| `queued` | `plan` — planner agent → `Video.plan`, `title`, one `Clip` row per scene | `generating` |
| `generating` | `generate` — thumbnail if missing, start/end frames if missing, every clip without a `storage_key`, then stitch | `reviewing` |
| `reviewing` | `review` — reviewer agent watches `final.mp4` | `generating` if clips were flagged and `review_rounds < 1`; else `approved` if the pipeline auto-approves and the score is high enough; else `awaiting_approval` |
| `awaiting_approval` | — waits for the human | `approved` / `rejected` |
| `approved` | `publish` — set `publishing`, commit, upload, store `youtube_id` | `published` |

Terminal or resting: `published`, `rejected`, `failed`, `archived`.

- Any exception in a stage → `status=failed`, `failed_status=<where it was>`, `error=<plain
  sentence>`. Retry sets `status` back to `failed_status`.
- A video found in `publishing` when the app starts was interrupted mid-upload → `failed`
  with "The upload was interrupted. Check your YouTube channel; if the video is not there,
  press Retry." (Y2). `# ponytail:` we do not query YouTube to auto-resolve this.
- Before `plan`, `generate` and `review`: `costs.check_budget(video, upcoming_usd)` (C3).
  For `generate`, `upcoming_usd` = missing clip seconds × the video price, plus the
  thumbnail and any missing frame pictures × the image price, plus a flat
  `costs.SPEECH_RESERVE_USD` ($0.02) per missing narrated clip when another provider's
  narrator will speak its line.

## The worker loop (`scheduler.py`)

One task, one video at a time (`# ponytail:` sequential; parallelise clips if speed matters).

```
every 30 s:
    create_due_videos()     # active pipeline and now ≥ last_run_at + every_days → queue videos_per_run
    while a video is in queued | generating | reviewing | approved:  advance(oldest)
    take_due_snapshots()    # published videos whose next checkpoint has passed
    run_due_analysis()      # per pipeline, at most once a day, only if new mature snapshots
    retention.clean()       # at most once a day
```

Blocking work (ffmpeg, Google API client) runs in `asyncio.to_thread`. "Make a video now"
just inserts a `queued` row; the loop picks it up.

Snapshot checkpoints, hours after publish: `1, 6, 24, 48, 72, 168, 672` (research §6).
Views / likes / comments come from the Data API at every checkpoint. Average view duration,
average % viewed, shares and subscribers gained come from the Analytics API and are only
requested from the 72 h checkpoint on — that API lags 48–72 h and is daily. "Mature" for the
analyst means a snapshot at 72 h or later.

## Agents and context discipline

Every agent is one file: an output model, a short instruction string, and one async function.
All of them go through `agents.base.run_agent(agent, prompt, *, stage, session, config, reason,
video=None, pipeline=None)`, which runs the agent and writes the CostEvent from the run's usage numbers.
`build_model` runs each role where Settings says (docs/15): Google's `GoogleModel`, Pydantic AI's
`OpenRouterModel` on OpenRouter, `OpenAIResponsesModel` on OpenAI (always at OpenAI's own
address, whatever `OPENAI_BASE_URL` says), and `OpenAIChatModel` over an OpenAI-compatible
connection on Sunra and your own server. With no key for its provider — or, for your own
server, no address (its key is optional, sent only when it has one) — that role fails before
any request, even in practice mode. Effort goes out as
Pydantic AI's shared `thinking` setting, except on Sunra and your own server, where it is not
sent (a server may reject it) and the row reads "Effort: set by the server".
A Google run is priced from the price table. An OpenRouter run is recorded at OpenRouter's own
cost: the sum of `usage.cost` over every answer in the run (a retry is a second answer). If an
answer carries none, the run is priced from the table when its id is listed, else recorded at the
flat text reserve with "estimated" in the reason. OpenAI, Sunra and your-server runs are priced
tokens × the model's rates (the table, then the price store).
No agent has tools, memory or multi-turn history. Each is a single call with a small,
purpose-built prompt:

| Agent | Sees | Returns |
|---|---|---|
| planner | The pipeline brief rendered as ~15 lines · usable characters/settings, if any · up to 10 active lessons (you-sourced first) · the last 15 titles · allowed clip durations | `VideoPlan`: `title, hook, description, tags, style_bible, thumbnail_prompt, scenes[{prompt, seconds, narration, asset_ids, speaker_id, start_frame, end_frame, continues}]` |
| reviewer | The stitched video · the plan's title, hook and scene list with timestamps | `Review`: `score (1–10), summary, bad_clips[{index, problem, better_prompt}]` |
| analyst | A compact table of the pipeline's last ≤20 published videos (title, hook, seconds, views, likes, avg % viewed, your rating) · current lessons | `lessons_to_add[]`, `lesson_ids_to_retire[]` |
| helper.ask | The question · the 5 best-matching help articles · a 5-line app state summary | A short plain-language answer |
| helper.suggest | One sentence from the user · the preset names | A filled-in pipeline form |

`style_bible` (a few sentences describing look, palette, character) is prepended to every
clip prompt — that is how clips stay visually consistent. The thumbnail is generated first.
Without start and end frames, it is passed to every clip call as a subject reference image
(research §1), with the scene's character and setting pictures, for the same reason.
With smooth scenes on, each clip's start and end frame pictures are drawn next (stage `frames`),
using those same references and the thumbnail; the clip itself then receives only its frame
pictures and up to two character appearance pictures, and animates between the frames.
When the previous scene's end picture is on disk, a scene that `continues` uses it as its start
frame, so the two clips join without a jump (docs/06-keyframes.md).
Clips are independent calls of 3–15 whole seconds each (the model's limit), so a 60 s Short is
four or more clips. We do not use the model's "extend" feature: separate clips are simpler to
retry and to regenerate one at a time.

## Media (`media.py`) and practice mode

```python
async def generate_clip(prompt: str, seconds: int, *, references, frames=(), settings) -> MediaResult  # bytes + units + input tokens
async def generate_image(prompt: str, *, references=(), settings) -> MediaResult  # thumbnails, frames and asset pictures
```

Both real versions use the Interactions API (`client.interactions.create`, research §1–2),
always with `delivery: "uri"` for video so there is one download path, and a generous
timeout — latency is undocumented. Video cost = seconds × tokens-per-second for the
resolution × the video output rate (≈ $0.07 per second at 720p).

Google's versions start with `if settings.practice_mode:` and return `practice.clip(...)`, a
coloured test clip from ffmpeg's `lavfi` source (free, instant, no network). `youtube.upload`
does the same and returns a fake id starting with `practice-`. Practice results are recorded
as cost events of $0 so the UI still has something to show. Text agents are not faked in
practice mode, on either provider — they cost cents and make the practice run meaningful. Generating in
practice mode also sets `Video.practice`; publish treats such a video as practice
whatever the switch says now, so its coloured clips never reach YouTube.

**Other providers.** `generate_clip`, `generate_image` and `voice.speak` keep their signatures
and pick by `settings.video_provider` / `image_provider` / `voice_provider`: `google` is the
code above; anything else goes to `providers/<name>.py` with the same inputs (prompt, seconds,
resolution, frames, labelled references) on a client from `providers.client()`. Pictures are
stored as PNG and speech is measured with `wav_seconds`, whoever made them. Designed voices
(`create_voice` / `delete_voice`) stay Google's; another voice provider speaks every narrated
line with `narrator_voice`, mixed over a silent clip like a character's voice-over. Practice
off without the provider's key fails before any request and points to Settings → API keys.
A link a provider hands back is followed with the key only on its own API (same scheme, host
and port); uploads and files are fetched without it. From a confirmed finished job on, or
a job still running when the 10-minute wait ends, any failure is `PaidButNotDelivered`.

**Dry run.** In practice mode a non-Google provider always gets `dry_run.transport(...)` and
the key `dry-run`, whatever `.env` holds: the real provider code builds, sends, polls and
downloads, but the fake in `providers/dry_run.py` answers instead of the network. It answers
each documented path in the provider's own shapes, checks every field the app relies on (a
mistake comes back as that provider's error, so a practice video fails instead of passing
silently), answers each job "in progress" once so poll loops run, and hands back the
`practice.py` files. Its reported costs are ignored: practice is recorded free.

## Storage (`storage.py`)

One small class, S3-shaped on purpose so an R2 / S3 version is a drop-in later (S1):
`put(key, data)`, `path(key)`, `exists(key)`, `delete(key)`, `list(prefix)`, `size(prefix)`.
Keys: `videos/{video_id}/clip_{index}.mp4`, `videos/{video_id}/final.mp4`,
`videos/{video_id}/thumb.png`, `videos/{video_id}/frame_{index}_start.png` / `_end.png`,
`assets/{asset_id}/appearance.png` / `style.png` /
`voice.wav` (`-practice` before the extension when made in practice mode). Reject any
key that resolves outside the media folder. Retention never deletes under `assets/`.
No interface class — there is one implementation.

## Costs (`costs.py`)

- `PRICES`: one dict, model id → rates, copied from `docs/research.md` with the date: the
  hand-checked prices. Any other model is priced from the price store,
  `Settings.model_prices`, filled when it is picked from a provider's list (docs/15):
  `rates_for(model, model_prices)` reads `PRICES` first (it never understates), then the
  store. Clips priced `per_second_by_resolution` fall back to `per_second`, then the dearest
  listed size. We do not use Pydantic AI's built-in cost figure: it does not
  know the video model. Use Argon's post-2026-12-01 rate ($4 / $20) from day one.
- `record(session, *, stage, model, reason, input_tokens=0, output_tokens=0, units=0,
  unit_kind="tokens", video=None, pipeline=None, cost_usd=None) -> CostEvent`. A given
  `cost_usd` is the provider's own figure for the call (OpenRouter's `usage.cost`, Sunra's
  `units`, the summed `usage.cost` of an OpenRouter wording step) and is recorded as it is;
  otherwise the price table prices it.
- `check_budget(session, video, upcoming_usd=0)` raises `BudgetExceeded` (C3).
- `summary(session, start, end)` → totals by stage, by pipeline, by day, per video, cost per
  view (spend on published videos ÷ their latest views), month to date vs budget, projection.

## HTTP API

JSON, prefix `/api`. Table models are returned directly unless noted.

```
GET  /status                         {checks:[{name, ok, message}], onboarding_done, practice_mode}
GET  /settings        PUT /settings  → the row plus read-only chosen:{slot:{name,price_text,rates}} for the closed picker rows (docs/15)
GET  /models?provider=&kind=[&refresh=1]  {models, fetched_at, source, problem} — one provider's list for the picker
GET  /settings/keys   PUT /settings/keys     → key presence and OpenAI server address only
GET  /updates                       last update check and server start time
POST /updates/check                 fresh check, same shape as GET /updates
POST /updates/apply | /restart       → {restarting: true}, or 409 if blocked
GET  /presets
GET  /pipelines       POST /pipelines        GET|PUT|DELETE /pipelines/{id}  (GET nests assets:[…])
POST /pipelines/{id}/assets  → Asset (201)   PUT|DELETE /assets/{id}   POST /assets/{id}/make/{aspect}
POST /pipelines/suggest   {description}  → pipeline fields (not saved)
POST /pipelines/{id}/run  {count:1..3, is_test}  → queued videos
GET  /videos?pipeline_id=&status=    GET /videos/{id}  → video + clips (each with file, start_frame, end_frame keys or null) + cost events + snapshots
POST /videos/{id}/approve | /reject {reason?} | /retry | /feedback {rating, note?}
DELETE /videos/{id}
GET  /media/{key}                    file from storage (FileResponse)
GET  /costs/summary?start=&end=      GET /costs/events?video_id=
GET  /insights?pipeline_id=          {lessons:[…], videos:[{id,title,published_at,views,likes,comments,avg_view_percent,cost_usd,pipeline_id,shares,subscribers_gained,snapshots:[{checkpoint_hours,views,avg_view_percent}]}]}
PUT|DELETE /lessons/{id}
GET  /youtube/status                 {connected, channel_title, needs_reconnect, can_connect}
POST /youtube/connect | /youtube/disconnect  → same shape as GET /youtube/status
GET  /help/articles                  POST /help/ask {question, page} → {answer}
```

Errors: `{"detail": "<one plain sentence the user can act on>"}`.

`PUT /settings/keys` and the three restart and update POSTs require a loopback host and, if
present, a loopback Origin. The key route saves changes to the repo-root `.env` and updates
the shared `Config` in place. It also accepts `google_client_id` and `google_client_secret`
without returning either. The SQLite Settings row never holds keys or Google sign-in details.

## Frontend

Routes: `/` home (system check, "Needs you" inbox, what is in progress, this month's spend) ·
`/pipelines`, `/pipelines/new`, `/pipelines/[id]`, `/pipelines/[id]/edit` · `/videos`,
`/videos/[id]` (player, plan, review notes, approve/reject, feedback, cost, viewer numbers) ·
`/analytics` (published video performance) · `/costs` · `/insights` (lessons) · `/settings` ·
`/setup` (the guide). The help drawer lives in the root layout.

- `src/lib/api.ts` — one typed `fetch` wrapper; all server access goes through it.
- `src/lib/modelPicker.ts` — the Settings picker as plain functions (filter, maker counts,
  sort, price words, a pick or confirmed price as a price-store entry; docs/15), rendered by
  `components/ModelPicker.svelte` under each AI-models row. `lib/providers.ts` holds which
  providers each slot allows.
- `src/lib/help/search.ts` — plain token-overlap ranking over the articles; no library.
- Components have three layers under `src/lib/components/`. `ui/` holds reusable atoms and
  molecules with plain props and snippets. It imports only other `ui/` components and pure
  helpers with no app types or API calls. `shell/` frames every page with the sidebar,
  Make a video dialog and Help drawer. Feature organisms in `components/` may use app types
  and the API. Lower layers do not import higher ones. Pages load data, choose organisms
  and hold page state. Testable logic lives in `lib/*.ts`.
- `src/lib/shell.svelte.ts` shares the Needs-you count, this month's spend and setup state.
- Pages with work in flight poll every 5 s. No websockets.
- Laptop first, usable at 375 px. Body type is 15 px (`--text-base`), with generous spacing,
  one obvious primary action per screen and plain words. Dev: Vite proxies `/api` to the backend. Production: `pnpm
  build` → FastAPI serves `frontend/build` with SPA fallback.

Help article shape: `{id, title, body, pages:[route…], keywords:[…], show_me?:{href, highlight}}`.
"Show me" navigates to `href?highlight=<element id>`; the layout scrolls to and pulses that
element.

## YouTube notes (`youtube.py`)

- `can_connect` means the Google client ID and secret are both set, or a legacy file exists at
  `Config.credentials_path` (defaults to `credentials.json` in the repo root). The saved pair
  takes priority. This is a local availability check, not proof Google accepts the details.
- Token at `data/youtube_token.json`; scopes exactly as in research §5. While the owner's
  Google app is in "Testing" the sign-in expires every 7 days: a failed refresh must surface
  as `needs_reconnect`, never as a crash (Y3).
- Upload with `containsSyntheticMedia: true`, `selfDeclaredMadeForKids: false`, and always an
  explicit `privacyStatus` (omitting it means public).
- Set the thumbnail only after `processingStatus == "succeeded"`; a thumbnail failure is
  logged on the video, it does not fail the publish.
- The reviewer sends the stitched video inline when under 15 MB, otherwise through the Files
  API (research §3–4). On OpenRouter it always goes inline, as a `video_url` part: OpenRouter has
  no file store.

## Testing

- `backend/tests`, pytest. A fixture gives each test a temp data folder, a fresh SQLite file,
  and isolated paths for saving keys and checking for legacy Google sign-in details.
- Text agents: Pydantic AI's offline test models through `agent.override(...)` (research §4).
  An OpenRouter run goes through the real `OpenRouterModel`, answered by canned chat completions
  from an `httpx2.MockTransport` client handed to its provider (docs/14, decision 6).
- Media: practice mode (real ffmpeg, tiny clips). YouTube: monkeypatch the functions in
  `youtube.py`. No test touches the network.
- API routes through FastAPI's `TestClient`.
- Frontend: vitest for pure logic only, plus `pnpm check` and `pnpm build`.

## Start-up

`start.command` and `start.bat` run `uv run python -m app` from `backend/`. The launcher builds
the frontend if missing, then starts `python -m app.serve` as a child. The child listens on
`127.0.0.1:8484` and opens the browser on its first run only.

The child shuts down gracefully with exit code 3 for restart or 4 for update (uvicorn's own
exit 3 for a failed start becomes 1). The launcher reopens it, applying any update while the
server is stopped. Updates fast-forward the tracked branch, run `uv sync --frozen`, and rebuild
the pages if frontend files changed. A failed step after the merge, or a crash in the first 60
seconds, rolls back to the previous commit using `git reset --keep` (only while HEAD is still
the installed commit) and restores its dependencies and pages; a merge refused before it starts
just restarts the same version. The launcher remembers the failed version until it is fully
closed. Changes to the launcher itself also take effect on the next full start.

The server checks for updates 10 seconds after starting and then hourly. Restart and update
wait for queued, generating, reviewing, approved or publishing videos to finish. Auto-update
is off by default, and a ZIP copy can restart but cannot update itself. See
[docs/11-restart-and-update.md](11-restart-and-update.md) for the full contract.
