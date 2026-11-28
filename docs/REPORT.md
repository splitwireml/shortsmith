# Build report — Shortsmith (2026-11-22)

All five sprints are done and committed locally (S1 `4b00bff`, S2 `ac3f904`, S3 `bbc61c6`,
S4 `a2059aa`, live-call fix `aad31a2`, S5 `57e8134`; nothing pushed). The real upload is
**still pending**: `data/youtube_token.json` did not exist at the end of the build (the Allow
click in the `yt-oauth` tab hasn't happened yet).

## What works
- The whole app: recipes with presets and one-sentence suggest, the video pipeline (plan →
  clips + thumbnail → stitch → review → one remake round → approval → private/unlisted/public
  upload), snapshots, the daily analyst and lessons, clean-up by age and size, money pages,
  budget caps, setup guide, help drawer with search, "Show me" and ask, practice mode.
- Checks at the end: backend `uv run pytest -q` **66 passed**; frontend `pnpm test` **20
  passed**, `pnpm check` 0 errors, `pnpm build` OK. `start.command` was tested from a fresh
  clone: it builds the pages on the first start, then serves them on 127.0.0.1:8484 with plain
  status messages. After the final clean-up, only the home page was checked in a browser.

## Verified with real APIs vs. practice only
- **Real calls, made through the app's own `pipeline.advance` so the ledger recorded them:**
  - Planner (Hydrogen, Pydantic AI structured output): worked, 15 s.
  - Thumbnail (Nano Banana 2.1): the first attempt got a 400 because the code sent
    `delivery: "inline"` for images. The fix is in the code and in `research.md`. The retry worked.
  - One 3 s 720p 9:16 Omni clip: thumbnail, clip, download and stitch took 59 s together.
  - Argon review of that clip: score 7.
  - The free Gemini key check in the status panel.
- **Only in mocks and practice mode:** everything on YouTube (OAuth connect inside the app,
  upload, thumbnail set, Data and Analytics stats), analyst and helper calls, a multi-clip video
  with real clips, the clip-remake path, and the Files API path for review uploads over 15 MB.

## Real spend (from the app's cost ledger)

| Stage | Model | Cost |
|---|---|---|
| planning | gemini-4-hydrogen | $0.0154 |
| thumbnail | gemini-nano-banana-2.1 | $0.0336 |
| video (3 s) | gemini-omni-1.2-flash | $0.2085 |
| review | gemini-4-argon | $0.0113 |
| **Total** | | **$0.2689** of the $10 cap |

The failed 400 attempt was rejected before any work started and was not billed.

## YouTube video id of the real upload
**None yet.** Once the token exists, close the app and run this one command:
`cd backend && uv run python ../scripts/real_run.py`
- It makes one 20 s Short (two 10 s clips at 720p), approves it on your behalf and uploads it
  **private** exactly once. Then it reads the stats once, including Analytics, and prints them.
- Expected cost: about $1.45, or up to about $2.15 if one clip is remade. The ledger would end
  at about $2.50 at most.
- It checks everything before spending anything. It refuses if the app is running, YouTube
  isn't connected or the sign-in has expired, the $10 ledger cap would be passed, or any real
  upload was ever attempted. Practice mode is switched back on at every exit.
- I ran it during the build with no token, and it refused correctly.

## Decisions you might not expect
- **New recipes start paused.** Saving a recipe never starts spending. The recipe page has
  one "Start the schedule" button, and it shows the monthly estimate.
- **Practice mode still makes real text calls**, as the spec asks (V5), so a practice video
  in the real app costs cents. Development and UI walkthroughs instead used
  `backend/tests/practice_server.py`: scripted AI, a fake key and temp data, so nothing can be spent.
- **Leftovers from the early real calls (1–4) are in your app:** they ran right after S3
  against the real `data/app.db`. You'll see a paused recipe "Real-call check (manager)"
  and its 3 s video #1, marked rejected. You can delete both; their costs stay in the ledger.
- **API key name:** the app reads the Gemini key from `GEMINI_API_KEY` or `GOOGLE_API_KEY`.
  Nobody opened `.env`; code only confirmed that a key is present.
- **Budget reserves:**
  - Before planning a real video, the whole video's estimate is reserved.
  - A review reserves $0.10.
  - Help, suggest and analyst calls also check the monthly cap.
  - Practice mode reserves no media cost.
- **Approvals:**
  - Auto-approve happens when the score is at or above the threshold.
  - Test videos never auto-approve.
  - Practice approvals say "Nothing was uploaded to YouTube".
- **Review suggestions I declined:**
  - Owner notes are never retired automatically, so more than 10 can be active. The
    planner still uses only 10.
  - Switching practice off while a practice video is still being made makes its remaining
    steps real.
  - A clip that was paid for but never arrived is recorded, but Retry pays for it again.
- **Tooling:**
  - `scripts/youtube_connect.py` is now part of `app/youtube.py`, with the same token path
    and scopes. The running `yt-oauth` process is unaffected.
  - pnpm was missing, so I enabled Node's bundled shim with
    `corepack enable pnpm --install-directory ~/.local/bin`. Undo it with
    `corepack disable pnpm --install-directory ~/.local/bin`.

## What is left
1. Click Allow in the `yt-oauth` tab (or use Connect YouTube in the app). Then run the
   command above and note the printed YouTube id here.
2. Nothing on YouTube has run live yet, so the first real publish is the real test of upload,
   thumbnail-after-processing and stats. Analytics data arrives 48–72 h after publishing.
3. The Google app is in "Testing", so the sign-in expires every 7 days. The app says so and
   offers Reconnect (Y3). Publishing the OAuth app removes that limit.
4. The app has no database migrations (v1). A later change to a table needs a fresh `data/app.db`.

## Open items (updated 2026-11-29)
Everything from the characters, start/end frames and step-by-step maker work (A1–A3, K1–K2,
W1) is tested only with mocks and practice mode. Details stay in each plan doc's Done notes.

**Untested with real calls.** One real character plus one two-clip smooth video, about $0.85,
covers every item below.
- Making a voice (`voices.create`): the exact call shape, whether `gender` is required, and
  whether it is billed. For now the cost is recorded as the sample's seconds.
  See `05-assets.md` Done and `research.md` §8.
- The speech call (`gemini-3.8-flash-tts`) and the WAV it returns. See `05-assets.md` Done.
- How Omni uses several labelled reference pictures, and the token price of those pictures.
  See `05-assets.md` Done.
- Omni given two frames and character faces in the same call: whether it works, and whether
  the frames count toward its limit of 6 pictures. See `06-keyframes.md` and `research.md` §9.
- How closely a clip ends on its end frame, and the real input cost of frame pictures.
  See `06-keyframes.md` Done.
- Who speaks (`09-who-speaks.md`): whether the clip model speaks every planned line, keeps a
  narrator's or a character's voice the same across clips, and lip-syncs dialogue. Making the
  video above in a "characters" recipe covers it too.

**Other media providers: dry runs only, no keys yet** (`08-providers.md`). Every request is
built from `research-providers.md` and checked only against the built-in fake. Before real use,
one small real call per provider and kind, with its key in `.env` and practice mode off:
- OpenRouter: a 3 s clip with first and last frames as data URLs, one picture, one speech line
  (WAV header and sample rate); that `usage.cost` reaches the ledger. Researched 2026-11-28
  (`research-providers.md` A1): data URLs are documented, and models whose catalog entry lacks
  `last_frame` now get the first frame only (`09-who-speaks.md`); live check still open.
- Sunra: `Authorization: Key` (documented and used by its JS client) or `Bearer` (its Python
  client) — researched 2026-11-28 (`research-providers.md` B), live check still open; the
  status, result and file shapes (the docs' example outputs are empty); the Nano Banana `text-to-image` fields
  (UNCONFIRMED); `units` in dollars for each model; how long file links last.
- OpenAI or compatible: `/images/edits` as JSON (sent) or multipart (the docs' example); that a
  `quality: high` 1152x2048 picture bills about $0.0424; the `/audio/speech` WAV header (a
  streamed WAV can carry a bogus length). Its speech models shut down on 2027-01-06.
- Speech from OpenRouter and OpenAI is priced from the table by audio seconds (no cost in the
  answer); the line's text side is not counted. Check against the first real bill.
- A job still running after 10 minutes is recorded as paid; the first slow real job shows
  whether 10 minutes is enough.

**Clean-ups, to do if these files grow.**
- `backend/app/pipeline.py` is 706 lines (speech moved to `clip_audio.py`). Move the scene
  assets, references and frame helpers into their own file. See `06-keyframes.md` K1 decisions.
- `backend/app/providers/dry_run.py` is 371 lines, one fake for three providers. Split it per
  provider if it grows. The recipe page is 349 lines.
- `frontend/.../AssetWizard.svelte` is about 390 lines. Move the Make calls into the make
  screens. See `07-asset-wizard.md` W1 close.

**Still open from the build** (see "What is left" above): the first real YouTube upload.
