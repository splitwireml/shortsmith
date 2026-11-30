# Feature: find models from each provider's own list, with prices; OpenAI on its own

Owner (2026-11-30): "i want a complete overhaul on model discovery using the proper api method so
with openrouter, i want typeable searchable list filtered for text/image/video, and if possible
also first a main provider within openrouter such as google or openai or whatever, then the models
and also pricing info … and a less sloppy page for this /impeccable. the same for sunro find out,
and also add OpenAi itself as another provider, can be used for agents as well as images (not
videos), even tts but check that out. OpenAi compatible still remains a thing."

Builds on docs/14 (O1: wording steps on Google or OpenRouter). API facts:
`docs/research-model-discovery.md` (2026-11-30); it wins over memory and over this doc.
Look: `PRODUCT.md`, and three mockups in `docs/ui-redesign/mockups/`: `settings--ai-models` (all
rows closed), `settings--ai-models--picker` (OpenRouter text list, maker chosen) and
`settings--ai-models--price` (Sunra clip model whose price must be confirmed). Each is a `.png` and
a `.html`. The plan wins where they differ.

## Intent

Every model box in Settings becomes a picker. For each part of a video (clips, pictures, voices) and
each wording step (planning, checking, learning, help), you choose a provider. You then choose a
maker, such as Google, OpenAI or Anthropic, and search that provider's live list. The list shows only
models of the right kind, with the provider's price. OpenAI becomes its own provider, for the
wording steps, pictures and voices. "Your own server" (OpenAI-compatible) stays as a separate
provider. Shortsmith never accepts a model it cannot price. Where a provider's price cannot be read
as one number, you confirm the figure to plan with.

Goals: live lists from OpenRouter, Sunra, OpenAI and your own server; maker → model → price in one
panel; search, sort and "show only" filters; wording steps on all five providers (the checker only
where it can watch video); one place where prices are stored.
Non-goals: model benchmarks or reviews; a separate "browse models" page; changing what a provider
call sends (the fields Shortsmith sends today stay); OpenAI speech through `gpt-audio-1.5`
(see "OpenAI speech").
Anti-goals: a new dependency; the page calling a provider directly (the server fetches every
list); a price taken on trust without the user seeing it.

## Facts that shaped this (research, 2026-11-30)

- OpenRouter: `GET /models` (no key today, docs say one is needed: send ours when we have it) has
  text models with per-token prices. Filter with `endpoints=/api/v1/chat/completions` and drop `:batch`
  and `:free` ids. Use `/images/models`, `/videos/models` (prices in `pricing_skus`, keys name the
  unit) and `/audio/speech/models` for the other kinds. Image and speech prices come from
  `/models?output_modalities=image|speech`. The maker is the id before `/` (strip a leading `~`); the
  display name is the part of `name` before `": "`. Video input is `"video"` in
  `architecture.input_modalities`.
- Sunra: `GET https://api.sunra.ai/v1/models?limit=10000` is public (267 rows), with kinds from the
  endpoint names and the maker from `owner`. It has 84 text models (`metadata.is_llm`), served as
  OpenAI-compatible chat at `https://api-llm.sunra.ai/v1`. Media prices are public, one card per
  model and endpoint (`/v1/pricing/model/{model_id}/endpoint/{endpoint}`), as a `display` string
  such as "$0.157-$0.627/sec". Text-model prices are not public.
- OpenAI: `GET /v1/models` needs a key and gives ids and `shutdown_date` only. There is no price
  or capability API, so Shortsmith keeps a short hand-written table. No OpenAI model watches
  video. Use `OpenAIResponsesModel`: GPT-6 refuses tools on Chat Completions while it reasons.
- Your own server: `GET {base}/models` gives ids only. Use `OpenAIChatModel` +
  `OpenAICompatibleProvider`, not `OpenAIProvider`, which keeps OpenAI-only flags.
- OpenAI speech: `gpt-4o-mini-tts` works until it shuts down on **2027-01-06**, and
  `/v1/audio/speech` has no successor. The only one-call replacement is `gpt-audio-1.5` on Chat
  Completions. It is a conversational model, not confirmed to read a script word for word, and its
  audio output costs about 5× as much. **Decision:** keep `gpt-4o-mini-tts` and tag it "Shuts down
  6 Jan 2027" in the picker. Revisit before that date.

## Providers and keys

- Provider values: `google`, `openrouter`, `sunra`, `openai` (OpenAI itself, now always
  `https://api.openai.com/v1`) and `openai_compatible` (labelled "Your own server").
- Allowed per slot (anything else is a 422):

| Slot | google | openrouter | sunra | openai | openai_compatible |
|---|---|---|---|---|---|
| video | ✓ | ✓ | ✓ | — | — |
| image, voice | ✓ | ✓ | ✓ | ✓ | ✓ |
| planner, analyst, helper | ✓ | ✓ | ✓ | ✓ | ✓ |
| reviewer (watches the video) | ✓ | ✓ | — | — | — |

- Config: `OPENAI_API_KEY` is OpenAI's only. New: `OPENAI_COMPATIBLE_BASE_URL` (default "") and
  `OPENAI_COMPATIBLE_API_KEY` (optional; many local servers need none).
  - `OPENAI_BASE_URL` no longer steers OpenAI. If it is set to anything other than OpenAI's address
    and `OPENAI_COMPATIBLE_BASE_URL` is empty, it is read as your server's address.
  - Never send `OPENAI_API_KEY` to your own server.
  - Existing `openai` rows keep meaning OpenAI. That is right for everyone who never set a custom
    address; the README says how to move a custom one.
- `OpenAIProvider` reads `OPENAI_BASE_URL` from the environment when `base_url` is None, so always
  pass OpenAI's address explicitly.
- Settings → API keys: an "OpenAI" row (key only), and a "Your own server" row (address, plus a key
  marked optional). Both are saved the docs/10 way.
- Status checks:
  - Your own server in use with no address: not ok, "Add your server's address under API keys."
  - A wording step on any provider with no key: not ok even in practice mode. Use O1's wording,
    generalised to name the provider.
  - Media-only providers keep today's practice-mode rule.

## Wording steps on every provider (`agents/base.py`)

`build_model` by provider:

| Provider | Model and connection | Effort | Cost |
|---|---|---|---|
| google | as today | as today | as today |
| openrouter | as O1 | as O1 | as O1 |
| openai | `OpenAIResponsesModel(id, provider=OpenAIProvider(base_url=OPENAI_URL, api_key=…))` | the shared `thinking` setting | tokens × price |
| sunra | `OpenAIChatModel(id, provider=OpenAICompatibleProvider(base_url="https://api-llm.sunra.ai/v1", api_key=…))` (the builder checks the class name and signature in 2.71) | not sent | tokens × price |
| openai_compatible | the same classes with your server's address and its optional key | not sent | tokens × price |

- "Not sent" means `thinking` is left out of the request, because a server may reject it. The
  Effort select shows "Effort: set by the server" and is disabled.
- "Tokens × price" uses `run.usage` input and output tokens. Do not use Pydantic AI's
  `genai-prices`: it raises on unknown ids.
- The reviewer rejects sunra, openai and openai_compatible with a 422 on save. `reviewer.py` keeps
  O1's inline video for OpenRouter.

## Prices: one store

- `Settings.model_prices`: a JSON column, default `{}`, holding
  `{model_id: {"rates": {...}, "name": str, "price_text": str, "source": "list" | "you"}}`.
  It is added by `db.init_db` like earlier columns.
  - `rates` use `costs.PRICES` keys plus two new ones: `per_second` (US dollars per second of clip
    or speech) and `per_second_by_resolution` (`{"720p": 0.0695, …}`).
  - Allowed keys: `input_per_1m`, `output_per_1m`, `per_image`, `audio_output_per_1m`,
    `per_second`, `per_second_by_resolution`, all ≥ 0. Anything else is a 422.
- `PUT /settings` takes `model_prices` (merged in, never replacing the whole dict). The page sends
  the entry for every model it picks, whether it came from the list or was typed in.
- `costs._price` looks in `PRICES` first (hand-checked, never understates), then
  `settings.model_prices[model]["rates"]`.
  - `estimate_*` and `record` already have the settings or the session.
  - Video: `per_second_by_resolution[res]`. If that resolution is missing, use `per_second`, else
    the highest listed rate (never understates). Speech `audio_seconds` × `per_second` works the
    same way.
  - An answer's own cost (OpenRouter, Sunra `units`) still wins in the ledger.
- Save rule for every slot: the model must be in `PRICES` or in `model_prices`, either already
  saved or in this PUT. The only exception is OpenRouter wording steps (O1's "must contain `/`"),
  whose answers carry their cost. A missing price is a 422 that says to pick the model from the
  list.
- `PRICES` gains OpenAI text models from the research C2 table: `gpt-6.2-astra`, `gpt-6.2-sol`,
  `gpt-6.1-terra`, `gpt-6-luna`, `gpt-6-sol`, `gpt-6-astra`, `gpt-5.4-mini`, `gpt-5-nano`,
  `gpt-4o-mini`. It also gains `gpt-image-2.6-flare` and the 2.5 pair, priced per picture like
  2.6 sunburst.
- `GET /settings` adds a read-only `chosen`: `{slot: {name, price_text}}` for the closed rows. It
  comes from `model_prices`, then the built-in Google and OpenAI tables, then `{name: id,
  price_text: ""}`.
- `# ponytail:` a chosen model's price is a snapshot from when it was picked. Pick it again to
  update. `model_prices` is keyed by id alone, so if two providers list the same id, the last pick
  wins.

## Model lists (`app/catalog.py`, `GET /api/models`)

`GET /api/models?provider=<p>&kind=<text|image|video|speech>[&refresh=1]` → `{models, fetched_at,
source: "live" | "cache" | "built_in", problem}`. A kind the provider lacks is a 422. A network
failure is still a 200, with the built-in list (Google, OpenAI) or `[]`, and a plain `problem`.

One row:

```
id, name, maker, maker_name, created (unix s | null), context (int | null),
abilities: [thinks, reads_pictures, watches_video, start_picture, reference_pictures, vertical],
price_text, rates (| null), confirm: {unit, suggested} | null, shuts_down (date | null), note (| null)
```

- `rates` null means the user must confirm a price. `confirm.unit` is `per_1m_tokens`
  (in and out), `per_image`, `per_second` or `per_minute` (speech, stored as `per_second` = x/60).
  `suggested` is the highest number in `price_text` (never understates), or null.
- One plain function per provider, each with a `# ponytail:` comment for its known gaps:
  - **google:** built in, from `PRICES` (`gemini-*` ids) with friendly names. No network.
  - **openrouter:**
    - text: `/models?endpoints=/api/v1/chat/completions`, keep `output_modalities == ["text"]`,
      drop `:batch` and `:free`. Rates from `prompt`/`completion` × 1e6. `thinks` = `reasoning` in
      `supported_parameters`.
    - video: `/videos/models`. Read `pricing_skus` keys matching `duration_seconds[_with_audio][_<res>]`
      (dollars a second) or `cents_per_[video_output_]second[_output][_<res>]` (÷100) into
      `per_second_by_resolution`. Any other key means confirm. `vertical` means `9:16` is in
      `supported_aspect_ratios`. `start_picture` means `supported_frame_images` is not empty.
    - image and speech: the dedicated lists, with prices joined from
      `/models?output_modalities=…`. Their units are unconfirmed, so show the text and confirm per
      picture or per minute.
    - Send the OpenRouter key when we have one, and `Accept-Encoding: gzip`.
  - **sunra:** one `/v1/models?limit=10000` call. Kinds from endpoint names:
    - video: `text-to-video`, `image-to-video`, `reference-to-video`
    - image: `text-to-image`, `image-editing`, `image-to-image`, `edit`
    - speech: `text-to-speech`
    - text: `metadata.is_llm` with a `chat/completions` endpoint
    Media price cards are fetched alongside the list, at most 8 at a time, and cached with it.
    A single figure in `display` ("$0.42/sec", "$0.08 per requested second") becomes `per_second`
    (`per_image` for pictures). Ranges and token prices need a confirm. Text models have no public
    price: confirm per 1M tokens. Every Sunra media row except the Gemini ones carries `note`:
    "Shortsmith sends the usual fields (prompt, 9:16, length, size). This model may want
    others."
  - **openai:** the hand-kept table (research C2: text, image, `gpt-4o-mini-tts` with
    `shuts_down`). With a key, `/v1/models` adds unknown ids as confirm rows and hides past
    `shutdown_date`s. Without one, the table plus `problem`: "Add your OpenAI key to see every
    model."
  - **openai_compatible:** `{base}/models`. Every id appears for every kind except video, and every
    row is a confirm row with `suggested` 0 (a local server is free).
- Cache in memory per (provider, kind) for an hour; `refresh=1` skips it. Lists are free GETs, so
  practice mode may fetch them. Tests answer them with `httpx.MockTransport` and never touch the
  network.

## The picker (frontend; mockups win on look)

- Settings tab "Advanced" becomes **"AI models"**. Keep the tab id `advanced` and every `?highlight`
  id. The card has two groups: "Making the video" (Clips, Pictures, Voices, plus the narrator
  voice row as today) and "Writing and checking" (4 rows, each with its Effort select).
- **Closed row:** one button showing the provider tag, the friendly name, the id in mono, the price
  and a chevron, with `aria-expanded` set. Only one picker is open at a time, inline under its row.
  It is not a modal.
- **Open picker, top:**
  - A title naming the slot, and Close.
  - Provider pills (a radio group, only those allowed for the slot). "not set up" shows beside a
    provider that has no key, or no address for your own server.
  - Search, with a placeholder giving the count, e.g. "Search 350 models by name, maker or id".
  - Sort: Cheapest first, Newest first, Name A to Z.
  - "Show only" chips from the row abilities: text has Thinks, Reads pictures, Watches video;
    video has Vertical 9:16, Start picture, Reference pictures. On the checker, "Watches video" is
    on and cannot be turned off. On Clips, "Vertical 9:16" starts on.
- **Body:** makers on the left (All makers, then makers by count, each with its count; search
  narrows the counts too), and models on the right.
  - Each model row: the name with its ability tags and an "In use" badge on the current model;
    then the id, context and month; the price on the right, in tabular figures.
  - Prices read "$2.00 · $10.00 / in · out, per 1M tokens", "$0.42 / per second", "$0.042 / per
    picture", "$0.03 / per minute of speech", or the provider's own text with "Sunra's range".
    Free reads "Free".
  - A row with `note` or `shuts_down` shows it as a small line.
- **Picking:**
  - A row with `rates` sets that slot's provider and model in the form, adds the `model_prices`
    entry, and closes the picker. Save settings saves, as today.
  - A row with `confirm` opens the confirm box inside the row (mockup `--price`): the provider's
    own price text, a number box pre-filled with `suggested`, "Use <name>" and Cancel.
  - "Use an exact model id" opens the same box with an id field. This is the main path when your
    server's list fails.
- **Footer:** "<Provider>'s list, updated N minutes ago", with "Refresh list" (`refresh=1`).
- **States:**
  - Loading: five skeleton rows, never a centred spinner.
  - `problem`: a Notice in the panel, and the built-in rows if there are any.
  - No match: "No models match "<text>"", with a "Clear search" button.
  - A provider with no key or address: the list still shows where public, with "Add your key under
    API keys" linking to `?highlight=api-keys`.
- **Keyboard:** the search box is a combobox over the listbox (`aria-activedescendant`).
  - ↑/↓ move, Enter picks, Esc closes and returns focus to the row button.
  - Makers and pills are reachable by Tab.
  - Focus goes to search when the picker opens.
- **Small screens (< 700px):** the makers list becomes a select above the models. Rows stack the
  price under the name.
- **Code:**
  - Logic as plain, tested functions in `lib/modelPicker.ts`: filtering, maker counts, sorting,
    price wording, and turning a confirm into a `model_prices` entry.
  - `lib/components/ModelPicker.svelte` and a row component; reuse `ui/` (Badge, PillGroup,
    InputAffix, Notice, Button). It replaces `MediaChoices.svelte` and the wording rows in
    `routes/settings/+page.svelte`.
  - `lib/providers.ts` keeps the slot → allowed providers rules and labels. Its default-model
    tables go, because the picker sets the model.
  - Tokens only, no raw colours (docs/12 rule). The mockup `.html` uses token names in a `<style>`
    block, not inline styles.

## Docs and help

`docs/02-architecture.md` (catalog module, model_prices, providers), `docs/08`/`docs/14` (one line
each pointing here), `README.md` (OpenAI vs your own server; moving a custom `OPENAI_BASE_URL`),
`help_articles.json` (`advanced-settings` becomes the AI models article; `other-providers`,
`api-keys`). Keep ids and keywords.

## Tests (behavioural, no network, never the real `.env`)

- **M1:**
  - `build_model` builds the right class for each provider. OpenAI is given OpenAI's address even
    when `OPENAI_BASE_URL` is set in the environment.
  - Sunra and your own server get no `thinking`.
  - A token-priced run records tokens × `model_prices` rates.
  - The reviewer is a 422 on sunra, openai and openai_compatible.
  - `OPENAI_API_KEY` never goes to your server (a MockTransport handler checks the header).
  - Config: the `OPENAI_BASE_URL` fallback.
  - PUT: `model_prices` merges, a bad key or a negative rate is a 422, and an unpriced id with no
    entry is a 422.
  - Status: your own server with no address.
  - Old-DB test covers the new columns.
- **M2:** with canned catalogue files (trim them from the research samples):
  - OpenRouter text drops batch and free, the maker and name come out right, and rates come from
    the strings.
  - OpenRouter video `pricing_skus` become per-resolution rates; `video_tokens` becomes a confirm.
  - Sunra kinds come from endpoints; "$0.42/sec" becomes a rate; a range becomes a confirm with
    the highest figure; LLMs become confirms.
  - OpenAI without a key gives the table plus a problem.
  - Your own server gives confirm rows with 0.
  - Cache and refresh.
  - A failed fetch gives a `problem` and never a 500.
  - The `per_second_by_resolution` estimate, including a missing resolution.
- **M3:** vitest for `modelPicker.ts` (filter, maker counts, sort orders, price wording, confirm to
  entry). The reviewer's Chrome walk (below) covers component state.

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md, with its own manager (not O1's). The owner said
start at once, without waiting for O1. Three sprints, each with a fresh tester, coder and reviewer:
- **M2 first, now, in a git worktree.** Model lists (`app/catalog.py`, `/api/models`, the router
  line in `main.py`), backend only. It touches none of O1's files.
  - Run it in `git worktree add ../shortsmith-m2 -b m2-model-lists` (its own `uv sync`), so O1's
    unfinished changes never break its gate and the reverse.
  - When O1 is committed on `main`, rebase `m2-model-lists` on it, rerun the gate, and
    fast-forward `main`.
  - The `per_second_by_resolution` estimate in `costs.py` belongs to M1, not M2.
- **M1 after O1 is committed.** OpenAI on its own, your own server, wording steps on every
  provider, and the price store (backend). Minimal frontend: provider options, API keys rows, the
  disabled Effort select.
- **M3 after M1 and M2.** The picker and the AI models tab, frontend, built to the mockups; help;
  docs.

Then:
- **Workers (owner, 2026-11-30).**
  - Coder:
    - **agy with Gemini 4 Hydrogen, high effort:** hc template `agy-hydrogen-high`, running `agy
      --dangerously-skip-permissions --model gemini-4-hydrogen-high --effort high`.
    - Its first start in a folder shows "Do you trust the contents of this project?" with "Yes"
      already selected. Read the screen, answer with `hc keys <t> enter`, then send the task: the
      launch task is not delivered while the dialog is up.
    - If agy's quota runs out, the rest of the plan uses **Muse at max effort** (`wonder-full-max`,
      `muse-wonder-full-1.0`). The owner said "their 4 large model", but Muse's catalogue has no
      such id; `muse-wonder-full-1.0` is its current top model. Muse showed 99% weekly used, with
      a reset at about 04:00 on 30 Nov.
    - If agy never runs out, Muse is never used. If both are out, use `opus-max` and record it.
    - A fix round goes to the same coder.
  - Tester `opus-xhigh`.
  - Reviewer: a fresh `sol62-xhigh`. Read its footer first, because Codex quietly drops to
    GPT-6-Luna near its limit. The owner refreshed Codex (planner, 2026-11-30), so use a fresh
    `opus-xhigh` only if a Codex screen shows a limit or a model other than its template's.
  - For M3, tell the coder to read `PRODUCT.md` and
    `~/.claude/skills/impeccable/reference/mode-operate.md` and `operate.md` (Impeccable v4's rules
    for app and settings screens) before building.
  - The coder may start reading beside the tester (R-series precedent).
- **Coder assessment: enabled for this plan.** Follow `docs/coder-assessment.md`:
  - the assessor is `terra-xhigh`
  - checkpoints: after M2, at a coder switch, and final after M3
  - the log goes in `docs/15-assessment.md`
  Keep the log as you go. Send each checkpoint and carry on; never wait for the assessor.
- **Contract first:** check the M2 interfaces against the code now; check M1 and M3 again after O1.
  Record differences under "Manager decisions". Then commit this plan on `main`, naming only these
  paths: `PRODUCT.md`, `docs/15-model-picker.md`, `docs/coder-assessment.md`,
  `docs/research-model-discovery.md`, the three mockups (`.html` and `.png`) and
  `docs/ui-redesign/README.md`. O1's work is uncommitted in the same tree, so never use
  `git add -A`. Commit message: `Plan: model picker with live lists and prices; OpenAI on its own`.
- **Gates:** `cd backend && uv run pytest -q`; `cd frontend && pnpm check && pnpm build`. The build
  swaps the owner's live page; self-checks use a scratch build on 8487.
- **Reviewer walk (M3) on `PRACTICE_PORT=8486`,** run by the manager. Lists are answered by canned
  catalogue files, through a practice-server switch the coder adds; never the live network.
  1. Clips → OpenRouter → maker Google → pick a model with a per-second price → Save. The row shows
     it, and reloading keeps it.
  2. Planning → Sunra → a text model → confirm a price → Save. Money spent's estimate uses it.
  3. Checking: only Google and OpenRouter, with "Watches video" locked on.
  4. Keyboard only: open, search, ↓↓, Enter, Esc returns focus.
  5. Your own server with its list failing: the Notice, then an exact id with price 0.
  6. 390px wide: the makers select works, and nothing overflows.
  7. No key, address or price appears in any network response it should not.
- Commit each sprint locally (`M2: …`, `M1: …`, `M3: …`), **do not push**, add a "Done" note
  here, and report to `t5d` after each sprint (two lines of assessor summary when a checkpoint ran).
  Say "restart the app" (new columns and config).
- **Sharing the repo with O1's manager (`t114`):**
  - Port 8486 is O1's until O1 reports done; M3's walk comes later anyway.
  - Coders self-check on 8488, not 8487 (O1's coder).
  - Do not touch O1's files or terminals.

## Left to the builder

Exact copy; friendly names for the hand-kept tables; how the skeleton rows look; whether the row
component is its own file.

## Manager decisions

Manager `t11j` (`mgr-picker`), 2026-11-30. Contract checked against `59b7322` (M2) and O1's
`7e5c8f6` (M1, M3).

Order:
1. O1 landed before any sprint started, so **M1 runs now in the main tree and M2 at the same time
   in the worktree.** Both add the same lines in three places (decision 4). M2 joins `main` after
   M1 is committed: rebase, resolve those lines by hand, rerun the gate, fast-forward.
2. **`chosen` (GET /settings) moves from M1 to M3.** It needs M1's `model_prices` and M2's built-in
   tables, and M3 is the first sprint with both. M3's tester adds its pytest.
3. **The `per_second_by_resolution` estimate test moves from M2 to M1**, with the estimate itself.

M1 and M2 shared lines (both sprints write exactly these):
4. `config.py`, after `openai_base_url`: `openai_compatible_base_url: str = ""` and
   `openai_compatible_api_key: SecretStr = SecretStr("")`. `conftest.make_config` blanks both.
   `app/providers/__init__.py`: `OPENAI_URL = "https://api.openai.com/v1"`. M1 does the
   `OPENAI_BASE_URL` fallback as a Config validator that fills `openai_compatible_base_url`, so every
   reader just reads that field.

M2, model lists:
5. Files: `app/catalog.py`; the route in `app/api/catalog.py` (like `api/costs.py` and `costs.py`);
   the router line in `main.py`; `tests/test_catalog.py`; trimmed canned files in
   `tests/catalog/`. M3's practice-server switch reuses those files.
6. Tests fake the network the way `tests/test_providers.py::fake_network` does: they patch
   `httpx.AsyncHTTPTransport.handle_async_request` and answer from the canned files by host and
   path. So `catalog.py` uses `httpx.AsyncClient` with a short timeout. It does not use
   `providers.client()`, because in practice mode that is the dry-run fake. Lists are free GETs and
   work the same in practice mode.
7. The cache belongs to the app (`app.state`), so a fresh `create_app` starts empty. A list with a
   `problem` is not cached, so a newly added key shows the whole list at once. The hour is not
   tested.
8. `fetched_at` is the ISO 8601 UTC time of the fetch, and on a cache hit the original fetch.
   It is null when `source` is `built_in`. `source` is `built_in` whenever nothing was fetched,
   including `[]` after a failure.
9. Kinds: google, openrouter and sunra have text, image, video and speech. openai and
   openai_compatible have text, image and speech. An unknown provider or kind, or a kind the
   provider lacks, is a 422.
10. Google and OpenAI built-in rows take their rates from `costs.PRICES`, the one store.
    `catalog.py` holds only ids, friendly names, kinds, abilities and `shuts_down`.
    - Google's clip rates are `per_second_by_resolution`, from `video_output_per_1m` ×
      `VIDEO_TOKENS_PER_SECOND` (720p ≈ 0.0695).
    - An OpenAI table id not yet in `PRICES` is a confirm row until M1 adds it. M2 does not edit
      `costs.py`.
11. `price_text`: the provider's own words when it gives them (Sunra's `display`, unchanged), else
    Shortsmith's wording of `rates`, else "". Tests pin only Sunra's pass-through.
12. `confirm.suggested` is the highest number in `price_text` only when the text is in the
    confirm's own unit, otherwise null. For example, a clip priced per 1M tokens, or OpenRouter's
    token prices for pictures and speech. It is 0 only for your own server.
13. OpenRouter fields:
    - `maker` is the id before `/` (a leading `~` stripped). `maker_name` is `name` before ": ".
      The row's `name` is the part after ": ", or the whole name when there is no ": ".
    - Video SKU keys are read exactly as the plan says. A key without a resolution gives
      `per_second`. When several keys give one resolution, the highest wins.
    - `reference_pictures` is false on OpenRouter, because no field says so.
14. Sunra fields:
    - Row `id` is the `alias`, which is what Shortsmith sends. `maker` is the alias prefix, and
      `maker_name` is `owner.name`.
    - One price card per row: its first endpoint of that kind, in the plan's order. `# ponytail:`
      other endpoints may cost more, and Sunra's own `units` cost still wins in the ledger.
    - A card that fails makes its row a confirm row, with no `problem`. Endpoint names outside the
      plan's lists are ignored.
15. OpenAI with a key: an id not in the table goes to a kind by its name.
    - `image` or `dall-e` in the id: image. `tts`: speech.
    - `gpt-`, `chatgpt` or `o<digit>` ids with none of embedding, whisper, transcribe,
      moderation, realtime, audio or search: text.
    - The rest are dropped (`# ponytail:` OpenAI gives no kinds).
    - A past `shutdown_date` hides the row, table rows too; a future one fills `shuts_down`.
    - The key goes only to `OPENAI_URL`, whatever `OPENAI_BASE_URL` says.
16. Your own server: `maker` is the id before `/`, else `owned_by`. With no address it gives `[]`
    plus "Add your server's address under API keys." Only its own optional key is sent, never
    `OPENAI_API_KEY`.

Other:
17. Declined (O1 reviewer, passed on by the planner): "model names are never shown in the video's
    Cost tab". That is the video page, which is in neither M1 nor M3. It is a candidate for a later
    plan.

Coders (02:31): both agy coders ran out of quota about 8 minutes in ("Individual quota reached …
resets in 167h", and "AI credits balance is too low"). Muse showed 99% of its week used, with the
reset 1.5 h away, so the rule for both coders out applied: `opus-max` took over agy's uncommitted
work in both trees. M3 uses Muse (`wonder-full-max`) if it has reset by then, else `opus-max`.

Found by the assessor in agy's code, sent to the coders and testers:
18. A `model_prices` entry needs at least one allowed rate. An entry whose `rates` is empty is a 422.
19. Restating the plan: any OpenRouter `pricing_skus` key outside the two patterns makes the whole
    clip row a confirm row, even when other keys on it are known.

M1 tester's questions:
20. Your own server with no address is not ok when a wording step uses it, even in practice mode.
    When only pictures or voices use it, practice mode keeps today's rule (ok), because practice
    media never leaves the computer.
21. The keys API names the new fields `openai_compatible` (the optional key) and
    `openai_compatible_base_url` (the address). `make_config` also pins `openai_base_url` to OpenAI's
    address, so a shell `OPENAI_BASE_URL` never reaches a test through the fallback.

M2 tester's questions:
22. `abilities` is a list of the ability names that apply, as the plan's row shows.
23. An OpenRouter price below 0 (router rows such as `-1`) means the price varies, so that row is
    a confirm row.
24. `provider` and `kind` are both required; a missing one is a 422. A failed refresh leaves a good
    cached list in place (only good lists are written to the cache).

Reviews:
25. M1 review finding 5 is fixed another way. When the app saves your server's address, whatever
    the value (empty too), it also saves `OPENAI_BASE_URL` as OpenAI's address. Then the old
    fallback never brings back an address the user changed, and nobody has to edit `.env`.
26. For M3: Sunra lists no aspect ratios, so no Sunra clip row has `vertical`. On Clips, the
    "Vertical 9:16" chip starts on only when some row in the list has `vertical`. That keeps
    Google and OpenRouter as the plan says, and Sunra's clips stay visible.
27. `app/catalog/` is a package rather than the one file decision 5 named. agy's version was 862
    lines. The package mirrors `app/providers/`: `__init__` (the entry point and the cache),
    `rows`, and one small file per provider. The M2 reviewer's finding 7, to fold it back into one
    file, is declined.

M3, checked against `5d12580` (M1 and M2 on `main`):
28. **Coder:** M3 started at 03:05, when Muse still showed 99% of its week used, with the reset
    54 minutes away. The owner's order is agy, then Muse. So the tester starts at once, and the
    coder is Muse (`wonder-full-max`) from that reset. If Muse cannot run by 04:15, the coder is
    `opus-max`.
29. **`chosen`:** GET and PUT `/settings` both return the Settings fields plus `chosen`, which has
    one entry per slot: `video`, `image`, `voice`, `planner`, `reviewer`, `analyst` and `helper`.
    Each entry is `{name, price_text}`. It comes from, in order:
    - `model_prices[model]`;
    - the built-in rows for that slot's provider and kind (`catalog.google.rows`,
      `catalog.openai.table`; voice is `speech`, the wording steps are `text`);
    - `{name: <the model id>, price_text: ""}`.

    Amended at 03:16 so the closed rows can split amount and unit as the mockup does. Each entry is
    `{name, price_text, rates}`:
    - `rates`, taken from the first of these that has them:
      - the entry's rates;
      - the built-in row's rates, so Google's clips give `per_second_by_resolution` rather than
        Omni's token rates;
      - `costs.rates_for(model, model_prices)`, for example an OpenRouter twin;
      - otherwise null.
    - `name` is the entry's name, else the built-in row's name, else the id.
    - `price_text` is the entry's text, else the built-in row's text, else the server's wording of
      `rates`, else "".
    - The closed row runs `priceWords` on `rates` and falls back to `price_text`.
30. **`lib/modelPicker.ts` rules**, pinned by vitest:
    - Search: every word of the query, ignoring case, must appear in the row's id, name, maker or
      maker name.
    - "Show only": a row must have every chip that is on.
    - Maker counts are taken after search and chips. "All makers" comes first with the total, then
      the makers by count (ties by name).
    - Sorting; ties go by name, then id:
      - Cheapest first: by the highest rate the row lists, including by-resolution figures. Confirm
        rows go last.
      - Newest first: by `created`, with no date last.
      - Name A to Z.
    - Price wording uses `rates` and gives two parts (the amount, then the unit), as in the plan's
      examples.
      - A rate by resolution shows its lowest to highest.
      - Speech priced per second shows per minute (×60). Speech priced in tokens shows per 1M
        tokens, so the page needs no token-rate constant.
      - All rates 0 reads "Free".
      - A confirm row shows its `price_text`, or "Price not listed" when there is none. A Sunra
        range is labelled "Sunra's range".
    - Confirm to entry:
      - `per_1m_tokens` takes two numbers, in and out.
      - `per_image` gives `per_image`, and `per_second` gives `per_second`.
      - `per_minute` gives `per_second` = x/60.
      - The entry's `source` is `you`. A pick from the list copies the row's `rates`, `name` and
        `price_text`, with `source` `list`.
31. **Practice-server switch:** the practice server answers every list from
    `backend/tests/catalog/` through the same fake the tests use, kept in one place. Your own
    server's list fails there (walk step 5). The network is never used.
32. Decision 26 (when "Vertical 9:16" starts on) is part of M3.
33. The M3 tester's choices, accepted:
    - A confirmed entry's `price_text` is Shortsmith's wording of the confirmed figure, so the
      closed row shows the number used for planning.
    - The name sort ignores case.
    - "Sunra's range" labels a Sunra confirm row whose text has two or more dollar figures.
    - A span uses an en dash.
    - `startChips('reviewer')` is `['watches_video']`, and the component locks that chip.
34. The provider pills are a native radio group, not `ui/PillGroup`, because a pill must show
    "not set up" beside its name (the coder's call, accepted).
35. The tab is now called "AI models", so every message that still points users to "Advanced
    settings" changes to "AI models". That covers `assets.py`, `providers/openrouter.py`, the link
    in `CharactersAndSettings` and two help articles, and is done in M3's fix round.
36. M3 review finding 1: the closed row shows the price the ledger uses.
    - When the model is in `PRICES`, `chosen` shows `PRICES`' price, in the built-in row's form
      where there is one, as with Google's clips. An entry for the same id does not change it.
    - Otherwise `chosen` shows the entry's rates and text.
    - The name still comes from the entry, else the built-in row, else the id.
    - This replaces the order for rates and `price_text` in decision 29.
37. M3 review finding 10 is declined. The practice fake fails your own server's list by its host,
    and putting OpenRouter's address in as your own server on the practice server is not a real
    case. Practice switches stay out of the product code.
38. `ModelPicker.svelte` is 727 lines: 224 of script, 215 of markup and 286 of scoped style. The
    rows (`ModelOption`) and the confirm box (`ConfirmPrice`) are their own files, and the logic is
    in `modelPicker.ts`. A further split would not make it simpler, and the reviewer did not raise
    it. Accepted.

## Done

- **M1** (2026-11-30, commit "M1: OpenAI on its own, your own server, a price for every model"):
  OpenAI always at `api.openai.com`; "Your own server" (`openai_compatible`) for wording steps,
  pictures and voices; wording steps on all five providers (the checker on Google or OpenRouter
  only); `Settings.model_prices` with the save rule; estimates by resolution. Coder agy (quota out
  after 8 min), then `opus-max`. Gate: 269 passed, `pnpm check` 0 errors, vitest 198. Restart the
  app: new column and config.
- **M2** (2026-11-30, commit "M2: live model lists with prices, GET /api/models"): `app/catalog/`
  (one file per provider, decision 27) and `GET /api/models` with the plan's row shape, the cache,
  plain problems and the 422s. Tests answer every list from trimmed real catalogue files in
  `backend/tests/catalog/`. Built in the worktree beside M1, rebased on M1 with the decision-4 lines
  taken from M1. Coder agy (quota out after 8 min), then `opus-max`. Gate: 286 passed; no frontend
  change.
- **M3** (2026-11-30, commit "M3: the model picker and the AI models tab"): the "AI models" tab
  (id still `advanced`) with one inline picker per slot, built to the mockups. It has provider pills
  (with "not set up"), search, sort, "Show only" chips, a makers list (a select under 700 px), price
  wording and confirm boxes, "Use an exact model id", and the keyboard listbox. `chosen` is on
  `/settings` (decisions 29 and 36). The practice server answers the lists from the canned files
  (`tests/catalog_fake.py`). Help (AI models, other providers, API keys), `docs/02`, `docs/08`,
  `docs/14` and the README are updated. The coder was Muse (`wonder-full-max`) from its 04:00
  reset. The reviewer's walk on 8486 passed all seven steps. Gate: 293 passed, `pnpm check` 0
  errors, vitest 208, build done. Restart the app.
