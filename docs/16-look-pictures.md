# Feature: look pictures — a sample place and a sheet of sample characters per recipe

Owner's request (2026-11-30): "an update to the look and feel specification when making a new
recipe, it needs to generate an image and then there needs to be a feature that allows iterating
that same image forward. Two visuals, scene settings, and characters. General, not specific. Also
for characters, how to vary them, textual input, which will create a small grid pack of example
characters. Should show estimated costs, and use the visual image model specified." Asked what the
pictures are for once saved: "every video should match them, though keep a legacy option
available, plan it and start dev."

Read `docs/05-assets.md` (characters and settings, the practice-key rule) and the reference
pickers in `backend/app/pipeline.py` before building. This plan uses only calls the app already
makes (`media.generate_image` with references), so no new API research is needed.

## Intent

The recipe's look is not only words any more. In the "Look and sound" step you make two
**general** sample pictures in the recipe's art style:
- **Places:** one example scene of the kind of place these videos happen in. No people.
- **Characters:** one picture holding a grid of **6 example characters** (2 columns × 3 rows).
  A text box says how they should vary ("different ages, a few animals, all with big round eyes").

Each picture can be **carried forward**: type a change ("warmer light", "thicker outlines"), and
the next version is made from the current picture plus the change. Every version made in this
visit stays clickable, so a bad change never loses a good picture. The price of each make shows
before you press it, from the image model chosen under Settings → AI models, and the money spent
on look pictures during this visit adds up below the cards.

Once saved, **every new video is drawn to match them**: the look pictures ride along as
references on the video's picture calls (thumbnail and smooth-scene frames). The clips follow
those pictures, as they already follow the thumbnail and frames today. A per-recipe switch
"Videos match these pictures" keeps the **legacy** path: off means every call is exactly as
before (owner rule, `keep-legacy-behind-switch`).

These are general pictures, not the named characters and settings of `docs/05-assets.md`. Those
stay as they are, but when the switch is on, making their pictures also uses the matching look
picture as a style reference, so they match too.

Goals: two look pictures per recipe, made and changed in the recipe form (new and edit), prices
shown from the chosen image model, every provider that makes pictures, videos matching them, the
legacy switch.
Non-goals: look pictures as direct references on **clip** calls (the clips follow the frames and
the thumbnail, which already carry the look; video calls stay unchanged on every provider); more
than one picture per kind; storing every version on the recipe (only the one in use is saved);
moving recipe-less cost events onto a recipe after it is saved.
Anti-goals: any paid or real provider call in tests or walks; a change to a legacy recipe's
prompts, references or cost reasons; new dependencies.

## Approaches (picked: A)

- **A. The look pictures join the picture calls** (picked). Thumbnail and frames get them in
  the free reference places. Clips inherit the look through the frames (smooth scenes) or the
  thumbnail (frame-less). Picture calls are cheap and take refs on every provider, and video
  calls do not change.
- B. Also add them to every clip call. Rejected: the clip's 6 places are already used by the
  cast, the setting and the thumbnail. It changes the paid video call on every provider (OpenRouter
  `input_references` support per model is UNCONFIRMED, `docs/research-providers.md`), and the
  frames already carry the look.
- C. Words only: use the pictures just to settle `art_style`. Rejected by the owner ("every video
  should match them").

## Recipe (`PipelineBase`, columns in `db._NEW_COLUMNS["pipeline"]`)

| Field | Model default | Column DDL | Meaning |
|---|---|---|---|
| `match_look: bool` | `True` | `BOOLEAN NOT NULL DEFAULT 0` | The switch. Old rows read off = legacy; new recipes start on. |
| `look_setting_words: str` | `""` | `VARCHAR NOT NULL DEFAULT ''` | What kind of places (optional). |
| `look_cast_words: str` | `""` | `VARCHAR NOT NULL DEFAULT ''` | How the characters vary (optional). |
| `look_setting_key: str \| None` | `None` | `VARCHAR` | The places picture in use. |
| `look_cast_key: str \| None` | `None` | `VARCHAR` | The characters sheet in use. |

- A key is `looks/<32 hex>.png`, or `looks/<32 hex>-practice.png` when made in practice mode.
  POST/PUT `/pipelines` with a key not matching `^looks/[0-9a-f]{32}(-practice)?\.png$` → 422.
  This is the trust boundary, because these keys are read from disk and sent to a provider.
- **Usable** follows the practice rule of `docs/05-assets.md` through
  `assets.usable_picture_key(key, practice_mode)`, plus the file existing. In real mode a practice
  look picture counts as not made and is never sent.
- **Look is on** for a video = `match_look` and at least one usable look picture. Otherwise
  everything is legacy, byte for byte.
- Extend `tests/test_api.py`'s old-database drop list with the five columns (memory
  `new-recipe-column-old-db-test`), and assert an old row reads `match_look is False`.
- Retention never deletes `looks/` (it only deletes `videos/<id>/…` today; keep it so).

## Making a look picture (`backend/app/looks.py`, routes in `backend/app/api/looks.py`)

```
POST /api/looks   {kind: "setting" | "cast", art_style: str, words: str = "", change: str = "",
                   from_key: str | null = null, pipeline_id: int | null = null}
                  → 201 {key: str, cost_usd: float}
GET  /api/looks/price → {usd: float | null, model: str, name: str, practice: bool}
```

- The recipe may not exist yet (new recipe form), so the request carries the words itself, and
  the server keeps no draft. Every make writes a **new file** `looks/<uuid4 hex>[-practice].png`
  and returns its key. The form keeps the keys it made in this visit as its version list, and
  saving the recipe saves the one in use. Nothing is attached or moved on save.
- **New picture** (no `from_key`): `media.generate_image(prompt, references=(), …)`.
  - Places: `art_style` + "An example scene of the kind of place these videos happen in." +
    `words` + "No people. No text. Vertical."
  - Characters: `art_style` + "A character sheet: six different example characters in a grid of
    2 columns and 3 rows, each full body on a plain background, facing the camera, not touching." +
    ("How they differ: " + `words`) + "No text or labels."
- **Carry forward** (`from_key` + `change`): the `from_key` picture is the one reference. Prompt:
  `art_style` + "The same picture with one change: <change>. Keep everything else as it is: the
  art style, colours, light and layout" (+ ", and the grid of six characters" for `cast`).
- Refusals are 409 with one plain sentence:
  - empty `art_style`: "Describe how the videos should look first."
  - `from_key` with an empty `change`: "Say what to change first."
  - `change` without `from_key`, a `from_key` not matching the key pattern, or a missing file:
    "That picture could not be found. Make a new one."
  - a practice `from_key` in real mode: "That is a practice picture. Make a new one with practice
    mode off."
  - over budget: the `BudgetExceeded` sentence (`costs.check_budget(session, None,
    upcoming_usd=estimate_image_usd)`, $0 in practice), with nothing stored and nothing recorded
  - the provider refused: `pipeline._plain_message`
  An unknown or deleted `pipeline_id` is a 404.
- Works with **every** image provider (`generate_image` already routes by
  `settings.image_provider`). The Google-only rule for characters and settings does not apply.
- Cost: `Stage.look = "look"` (new). Model `settings.image_model`, `pipeline` = the recipe when
  `pipeline_id` is given, `free` in practice, reason "Look picture — places" / "Look picture —
  characters", plus ", changed" for a carry-forward. `cost_usd` in the answer is the recorded
  event's cost. `# ponytail:` a new recipe's look pictures stay recipe-less in the ledger (they
  count in the month, not per recipe); attach them on save if the owner asks.
- `/looks/price`: `usd` = `costs.estimate_image_usd(settings)`, or `null` when the model has no
  per-image price (catch the `ValueError`). `name` = the price store's name for the model
  (`settings.model_prices[model]["name"]`) or the id. `practice` = the switch.
- `# ponytail:` look files of a recipe that was never saved stay in `looks/` (about 1 MB each).
  Add a sweep if the folder ever matters.

## Videos matching the look (`pipeline.py`, `assets.py`, `agents/brief.py`)

When look is on (above), with the look pictures in this order: places, characters:
- **Thumbnail:** the refs it has today (asset appearance pictures, ≤6), then the look pictures in
  the free places, 6 at most in total. Then add one sentence to the thumbnail prompt:
  "Some reference pictures show this channel's look: a sample place and a sheet of sample
  characters. Match their art style, colours and light; do not copy them and do not draw a grid."
  Name only what was sent, so with only the places picture it says "a sample place".
- **Frames** (`_draw_frames`): the scene's asset refs, then the look pictures in the free places,
  then the thumbnail in the last place, 6 at most. The cast and setting come first because they
  are specific, and the thumbnail keeps the last place as today. Add the same sentence to the
  frame prompt when a look picture was sent.
- **Clips:** unchanged (approach A).
- The `_ref_count` text in cost reasons counts what was really sent, as today.
- **Characters and settings** (`assets.make_picture`): a character's appearance and style picture
  gets the characters sheet as one more reference. Put it after the appearance picture on a style
  make, and add "Match the art style of the character sheet; draw only this one character." A
  setting's look picture gets the places picture, with "Match the art style of the sample place."
  Practice rule as above. Off, or no usable look picture: today's call exactly.
- **Planner brief:** with `match_look` on, right after the `Art style:` line, add
  "Typical places: <look_setting_words>" and "Characters vary: <look_cast_words>", each only when
  its words are not empty. Off, or with empty words, the brief is byte for byte today's, which
  pins the legacy brief.

## Frontend ("Look and sound" step; keep the app's look: `PRODUCT.md`, Impeccable v4 `mode-operate.md`)

```
Look and sound
[Kind of video and tone      ] [How should it look?                         ]

Look pictures                                     Videos match these pictures [●]
Two sample pictures every new video is drawn to match. Off: made from the words alone, as before.
┌ Places ──────────────────────────┐ ┌ Characters ──────────────────────────────┐
│ What kind of places? (optional)  │ │ How should the characters vary?          │
│ [cosy forests, small villages  ] │ │ [different ages, a few animals, big eyes]│
│ [Make the picture]  about $0.03  │ │ [Make 6 example characters]  about $0.03 │
│ ┌──────┐                         │ │ ┌──────┐                                 │
│ │ 9:16 │                         │ │ │ grid │                                 │
│ └──────┘                         │ │ └──────┘                                 │
│ Change something                 │ │ Change something                         │
│ [warmer light       ] [Change]   │ │ [rounder faces      ] [Change]           │
│ Versions  ▢ ▢ ■ In use           │ │ Versions  ■ In use                       │
└──────────────────────────────────┘ └──────────────────────────────────────────┘
Made here so far: 3 pictures, $0.10 · Nano Banana 2.1 · Change in AI models
[Who speaks …]
```

- `frontend/src/lib/components/LookPicture.svelte`: one card, used twice (`kind` prop), placed
  in `StepLook.svelte` after the art-style field and before `VoiceStyle`. The switch uses the
  existing `ui/Switch.svelte`.
- **Make** is disabled until "How should it look?" has words, with the hint "Describe how the
  videos should look first." Making shows "Making…" on that card only. An error shows as a
  `Notice` on that card. **Change** needs a current picture and words in its box, and it
  clears the box after a success.
- **Versions:** the saved key (if any) plus every key made in this visit, newest last, as small
  thumbnails (`/api/media/<key>`). Clicking one sets the recipe field, and "In use" marks it.
  Practice pictures show the existing "Practice picture" badge (`isPracticeKey`).
- **Price line** from `GET /api/looks/price`: "about $0.03 a picture" (money format of the app),
  "Free in practice mode", or "Price not known for <name>". Model name, with a link to
  `/settings?tab=advanced`. Running total: sum of the `cost_usd` answers in this visit.
- In edit mode, pass `pipeline_id` so the cost lands on the recipe.
- `types.ts`: the five fields on `PipelineInput`/`Pipeline`. `blankRecipe()` gets
  `match_look: true`, empty words, `null` keys. **`recipeInput()` must copy the five fields**:
  it lists fields one by one, and leaving them out would drop them on edit.
- `recipeFacts`: a row "Look pictures": "Used in every new video" (on and at least one key) /
  "Made, switched off" (off and a key) / "None yet". The recipe page may show the two pictures
  small next to the facts (builder's call).
- `status.ts` stage labels: `look: 'Look pictures'`.
- Pure helpers in `frontend/src/lib/looks.ts` (+ vitest): `lookPriceText(price)` and
  `lookSpendText(count, usd)`. API calls go through `$lib/api`.
- Help article in `backend/app/help_articles.json`: "Look pictures" (keywords: look, style,
  picture, characters, grid, places, consistent, match). Say what the switch does and what each
  make costs.

## Tests (behavioural, no network, never the real `.env`)

Backend (`backend/tests/test_looks.py`, plus one case each in the existing brief / pipeline tests
where they already pin legacy):
- `POST /looks` in practice: a `looks/<hex>-practice.png` file exists, the answer has that key
  and `cost_usd == 0`, and a $0 `look` event is recorded with no recipe (or the recipe when
  `pipeline_id` is given).
- Practice off (`media.generate_image` monkeypatched):
  - a priced event is recorded and the key has no `-practice`
  - a carry-forward sends exactly the `from_key` bytes as its one reference, and its prompt holds
    the change
  - the `cast` prompt asks for six characters and holds the words
- Every 409 above (empty art style, empty change, missing / bad / practice `from_key` in real
  mode, over budget: no file, no event). Unknown `pipeline_id` → 404.
- `GET /looks/price` returns the table price and name for a priced model, `usd: null` for an
  unpriced one, and `practice` follows the switch.
- POST/PUT `/pipelines` with a bad key (`../x.png`, `assets/1/appearance.png`) → 422. A good key
  round-trips. An old DB row reads `match_look is False`.
- Practice video, look on with both pictures: the thumbnail call and each frame call get the look
  bytes (thumbnail: after the asset pictures; frames: before the thumbnail, ≤6), their prompts
  hold the look sentence, and the clip calls' references are unchanged.
- Same video with the switch off, or with only practice look pictures in real mode: thumbnail and
  frame references and prompts are identical to today's (legacy pin).
- A character appearance make with look on gets the sheet as a reference. With look off it is
  today's call.
- Brief: on with words gives the two lines after `Art style:`, and off is byte for byte today's.

Frontend (vitest): `lookPriceText` (price, null price, practice), `lookSpendText` (0, 1, many),
and `recipeInput` keeps the five fields.

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md: fresh tester, coder and reviewer per sprint,
one fix round, reviewer verdict on the fixes logged before the commit (the gap the docs/15
assessor found). Scope `backend/` + `frontend/` + `backend/app/help_articles.json` + this doc.

- **L1, backend:** fields and columns, `looks.py` and `api/looks.py` (with the router line in
  `main.py`), `Stage.look`, the pipeline, asset and brief changes, and the backend tests.
- **L2, frontend:** the Look step, the types, `recipeInput`/`recipeFacts`, the stage label,
  `looks.ts`, and the help article.
- L2's tester and coder may start beside L1 (R-series precedent): the API above is the contract.
  The L2 coder builds pages first and the tested `lib` module after your "tests final" message.
  Self-checks run on a scratch build served by the practice server on 8487 (memory
  `build-gate-hits-running-app`), never `pnpm dev` and never `pnpm build` in `frontend/` before
  the gate.
- **Workers (CLAUDE.md):**
  - tester `opus-xhigh`
  - coder `wonder-full-max` (Muse's week reset on 30 Nov 04:00). If its screen shows a usage
    limit, use `opus-max` and record it.
  - reviewer: a fresh `sol62-xhigh`. Press Esc on the Codex "hooks need review" dialog, then
    send the task. Read its footer first. If a Codex screen shows a limit or another model, use
    a fresh `opus-xhigh`.
  - The coder assessment is off for this plan.
- **Contract first:** before launching, check the field names, routes and pickers above against
  the code. Write any difference under "Manager decisions", so tester and coder build against the
  same file. Then commit this doc alone: `git add docs/16-look-pictures.md`, message
  `Plan: look pictures for every recipe`. Commit sprints as `L1: …` / `L2: …` by explicit pathspec,
  never `git add -A`. Do not push.
- **Gates:** `cd backend && uv run pytest -q`; `cd frontend && pnpm check && pnpm build`. The
  build swaps the owner's live page and the backend needs a restart. Tell the planner "restart
  the app" when L2 lands.
- **Reviewer walk (L2)** on `PRACTICE_PORT=8486` from a scratch build, run by you as an hc
  terminal, with headless Chrome over CDP if the devtools MCP is locked (memory
  `browser-self-check-fallback`):
  1. New recipe from a preset → Look and sound → Places: make → change "at night" → a second
     version → click the first → it says In use. The price line and running total are right.
  2. Characters: type how they vary → make the sheet → change → Save. The recipe page shows
     "Look pictures: Used in every new video".
  3. Make a practice video from it. Its thumbnail cost reason counts the look pictures among its
     references.
  4. Edit the recipe: the saved pictures show. Switch off → Save → a new practice video's
     thumbnail reason is as before.
  5. Make is disabled with no art style, and an error (stop the server mid-make) shows on the
     card and keeps the old picture.
  6. At 390 px wide the two cards stack and nothing overflows. Keyboard only works through the
     versions.
- **No real calls.** Practice mode and monkeypatched media only.
- **Finish:** a 10-line "Done" note at the bottom of this doc, then `hc send <planner> "<5 lines>"`.

## Left to the builder

The exact card styling, versions-strip size, and whether the recipe page shows the pictures. Also
the money format, wording polish within the sentences above, and where `_with_looks`-style
helpers live inside `pipeline.py`.

## Manager decisions

Contract check against the code (manager t12d, 2026-11-30), before any worker started:

1. **The look-key check sits in the routes, not in `PipelineBase`'s schema.** `PipelineBase` is
   also the output type of the "fill it in for me" agent (`agents/helper.py`). A `pattern` there
   would be shown to that model and could fail or retry its answer. So the five fields are plain
   (`str | None` for the keys). `looks.py` holds the one pattern as `is_look_key(key) -> bool`.
   POST and PUT `/pipelines` answer **422** "That look picture could not be found. Make a new
   one." for a key that does not match. `POST /looks` uses the same check for `from_key`.
2. **A suggestion never picks pictures.** `helper.suggest` returns the agent's answer with
   `look_setting_key=None`, `look_cast_key=None` and `match_look=True`. The form replaces itself
   with the suggestion, and a model must never name a file. Any words it fills in are kept.
3. **The `name` in `/looks/price`** is the name the AI models tab shows:
   `api.settings._chosen(settings)["image"]["name"]`. That is the price-store entry, else the
   built-in row (for example "Nano Banana 2.1"), else the id. The plan said "the store's name or
   the id", which would show the bare id for the default Google model.
4. **`POST /looks` checks in this order**, stopping at the first that fails. "Blank" means empty
   after `strip()`.
   1. Unknown or deleted `pipeline_id`: 404 (`api.pipelines._get_or_404`).
   2. Blank `art_style`: 409.
   3. Non-blank `change` with no `from_key`: 409 "could not be found".
   4. `from_key` with a blank `change`: 409 "Say what to change first."
   5. `from_key` failing `is_look_key`: 409 "could not be found".
   6. A practice `from_key` in real mode: 409, the practice sentence.
   7. `from_key` file missing: 409 "could not be found".
   8. Over budget: 409, the `BudgetExceeded` sentence.
   9. An unpriced image model in real mode (`estimate_image_usd` raises `ValueError`), or a
      provider error: 409 `_plain_message(exc)`. Asset makes already do this.
   A bad `kind` is a 422 from the body model. Nothing is stored or recorded on any refusal.
5. **Practice.** A make uses `settings.practice_mode` at that moment. In a video, whether a look
   picture is usable is judged with the `_generate` settings snapshot (`practice_mode or
   video.practice`), the same as for asset pictures.
6. **The look sentence** is appended to the thumbnail and frame prompts as their last paragraph
   (`"\n\n" + sentence`). It contains "this channel's look" and names only the pictures sent.
   Tests look for that phrase, and they compare legacy prompts whole.
7. **References.**
   - Frames: the scene's asset refs (what `_clip_references` gives, minus its thumbnail), then
     the look pictures, cut to 5, then the thumbnail. That is 6 at most.
   - The thumbnail reason's `_ref_count` counts the asset and look pictures that were sent.
   - Clip calls are untouched.
8. **Assets.** A make gets the look picture only when `match_look` is on and the matching
   picture is usable: the characters sheet for a character, the places picture for a setting.
   Otherwise it is today's call.
   - A style make sends the appearance picture first, then the sheet.
   - `_style_prompt`'s `has_reference` still means "the appearance picture is attached". So a
     sheet alone never makes it say "The same character".
9. **The brief** depends only on `match_look` and the words, as written above. `brief.py` stays
   pure and needs no pictures.
10. **Exact frontend text,** so tester and coder agree:
    - `LookPrice` = `{usd: number | null; model: string; name: string; practice: boolean}`.
    - `lookPriceText(price)`:
      - practice: "Free in practice mode"
      - else `usd` null: "Price not known for <name>"
      - else "about <formatMoney(usd)> a picture"
    - `lookSpendText(count, usd)`:
      - 0: `""` (the line is hidden)
      - otherwise "Made here so far: 1 picture, <formatMoney(usd)>" (or "N pictures")
11. **Running L1 and L2 together.**
    - Two Muse coders run at once.
    - `/api/looks` comes from L1. So the L2 coder self-checks on 8487 only after my "backend
      ready" message.
    - After editing the help JSON, the L2 coder runs `uv run pytest -q tests/test_help.py`.
12. **L1 review log** (fresh Codex `sol62-xhigh`; Muse `wonder-full-max` coder, no limit hit).
    The review had 6 findings.
    - Accepted and fixed:
      - Finding 1, for look pictures only: a picture that is paid for but never delivered is
        recorded, then the plain 409 is sent.
      - Finding 3: `from_key: ""` counts as a given key.
      - Finding 4: look files are read only when a thumbnail or frame is drawn.
      - Finding 5: one `_with_looks` helper serves the thumbnail and the frames.
      - Finding 6: no separate `changed` flag.
    - Declined: finding 2. Two cards racing for the last cents of the budget go over by one
      picture at most, the same as every other make.
    - The reviewer re-checked the fixes: all done, approved. Gate: 306 passed.
    - Not fixed here: the paid-but-not-delivered gap is older than this plan, and the thumbnail,
      frame and asset picture calls still have it. It is left as is.
13. **L2 review log** (fresh Codex `sol62-xhigh`; Muse `wonder-full-max` coder, no limit hit).
    - The walk on 8486 passed all six paths. It used a scratch build, headless Chrome over CDP,
      and an intercepted request for the error path.
    - The review had 7 findings.
      - Accepted:
        - Findings 1 and 3: the price reloads on mount, when the practice switch changes and on
          window focus. Make and Change wait for a loaded price.
        - Finding 2: Save and the steps wait while a make runs.
        - Finding 4: the AI models link opens a new tab.
        - Finding 6: the price is shown by Change too.
        - Finding 7: `withLooks` is dropped.
      - Declined: finding 5. The cards and the recipe page already badge practice pictures, and
        a Change on one in real mode gets the plain refusal with nothing spent.
    - On the fix check, 4, 6 and 7 were done. The rest:
      - 1: one window is left. The milliseconds while the sidebar's practice save is on its way
        on localhost. I accept it, since any charge still lands in the ledger.
      - 2, the "new problem": the whole step locks during a make, so the other card waits. That
        was my stated choice, the simplest way to rule out a second make of the same picture.
      - 3, a real new problem: my own wording ("Reload the page") could throw away an unsaved
        recipe. I had the coder replace it with a "Try again" button. I checked that myself
        over CDP: a failed price shows the sentence and the button, and Try again brings the
        price back. There was no second review round.

## Done

- Built on 2026-11-30 by manager t12d. L1 (backend) is commit 9b96712 and L2 (frontend) is the
  commit that adds this note. No paid or real call was made.
- **Backend:** the five recipe fields, `POST /api/looks`, `GET /api/looks/price` and
  `Stage.look`. With the switch on, the look pictures are references on thumbnails, frames and
  character and setting pictures. With it off, which is how every old recipe reads, the calls
  are exactly as before. Tests pin that.
- **Frontend:** the two cards in Look and sound (make, change, versions, price, running total),
  the switch, a "Look pictures" fact with the two pictures on the recipe page, the stage label
  and the help article.
- **Gates:** backend 306 passed. Frontend: svelte-check 0 errors and 0 warnings, vitest 219,
  build done.
- **Workers:**
  - Testers: Opus xhigh.
  - Coders: Muse `wonder-full-max`, with no limit hit.
  - Reviewers: fresh Codex `sol62-xhigh`. Esc closed the hooks dialog, and the footer showed
    GPT-6.2-Sol xhigh.
  - Contract first held: no tester's case needed changing. The only test edits were the new
    fields in two old fixtures.
- **Reviews:** the L2 walk passed all six paths. Each review and its fix-check verdict is
  logged in decisions 12 and 13.
- **Left as is:**
  - A picture paid for but never delivered is recorded for look pictures only.
  - Two makes can race for the last cents of the budget.
  - The practice switch's save leaves a moment while it is on its way.
- **Unproven:** no real look picture was made, so no one has seen whether a real model draws the
  2 × 3 character sheet as a grid.
- **Restart the app.** The owner's app on 8484 already serves the new pages. Until the backend
  restarts, the Look step says the price could not be checked.
