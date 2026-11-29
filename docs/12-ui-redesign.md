# Feature: UI redesign with atomic components

Owner's requests (2026-11-29, in a design review of the mockups in `docs/ui-redesign/`):
"this is pure bootstrap design, we need to redesign for a modern easy to use and efficient
look" · "instead of some really long pages it would be better to have tabs … any of the
sections should be reachable" · "can we not have viewer analytics per video" · "i want to
develop this into the application with proper atomic component design".

This reverses one rule in `docs/02-architecture.md` (Frontend): "A handful of shared
components … Do not build a component library." From this plan on the app has a small,
layered component set. `AGENTS.md` still applies in full: every shared component below names
at least two places that use it, and there is no new dependency.

**References.** `docs/ui-redesign/README.md` lists every mockup. Each screen and state has a
`.png` (the picture) and a `.html` (exact sizes, colours and wording). `reference/tokens.css`
and `reference/icons.md` are ready to use. `fonts/` holds the font files.

## Intent

Rebuild the look and the page structure of the web app so that it reads as one designed
product, the next thing to do is always visible, and no page needs a long scroll.

Goals
- One shell on every page: a dark sidebar with the navigation, "Make a video", the number of
  videos waiting for approval, this month's spend and the practice-mode state.
- Long pages become tabs or steps. Any tab or step is one click away and has its own address.
- A small set of shared components built in layers, so a button, a badge or a tab looks and
  behaves the same everywhere.
- A new Analytics page, and viewer numbers on each published video with the lesson learned
  from them.
- Every screen in `docs/ui-redesign/mockups/` is built to match its mockup.

Non-goals
- No change to what the app does: the video pipeline, money rules, practice mode, YouTube,
  scheduling and lessons work as they do today.
- No new API routes. One existing route returns four more fields (see Backend).
- No dark theme, no theme switch, no animation beyond the existing highlight pulse.
- No change to wording rules: plain words, the same names (recipe, Needs you, Money spent).

Anti-goals
- A CSS framework, a UI kit, an icon package, a chart library, or any other new dependency.
- A request to any outside server from the page (fonts are served by the app itself).
- A component with one user that only wraps markup, or a prop nobody passes.
- Inline styles copied from the mockup `.html` files into the app.
- Losing an element `id` that a help article's "Show me" points at (list under "Tabs, steps
  and Show me").

## What stays exactly as it is

- `lib/api.ts`, and the rule that every page calls `api.get` / `api.post` / `api.put` /
  `api.del` directly.
- `lib/status.ts` wording, `lib/format.ts`, `lib/sort.ts`, `lib/estimate.ts`,
  `lib/providers.ts`, `lib/voiceStyle.ts`, `lib/assetSteps.ts`, `lib/assets.ts`,
  `lib/youtube.ts`, `lib/help/search.ts`, and all their tests.
- Every rule about practice mode on the video page (which button label shows, what approving
  does), copied as it is into the new components.
- Polling: pages with work in flight ask again every 5 seconds. No websockets.
- The `?highlight=<id>` scroll-and-pulse in the root layout and `lib/highlight.ts`.
- Routes, except two additions: `/analytics` and `/pipelines/[id]/edit`.

## Approaches (picked: A)

- **A. Plain CSS tokens in `app.css`, and our own Svelte components in three layers.** No
  dependency, matches the stack ("plain CSS"), and every value in the mockups already has a
  token name. The work is writing about twenty small components once.
- B. Tailwind with a component kit (shadcn-svelte, bits-ui). Rejected: three or more new
  dependencies against `AGENTS.md`, a build step to configure, and the kit's look would still
  have to be restyled to match the mockups.
- C. Restyle `app.css` only and keep the pages. Rejected: it gives new colours but not the
  shell, the tabs or the steps, which is what the owner asked for.

## Design tokens

`docs/ui-redesign/reference/tokens.css` is the whole token set: fonts, type sizes, colours,
radii, control heights and layout sizes, each with a comment saying where it is used. In R1
it replaces the `:root` block in `frontend/src/app.css`.

Rules
- Components and pages use token names only. A raw hex colour or pixel font size outside
  `app.css` is a review finding. Spacing inside a component may be plain pixels.
- **Fonts are served by the app.** Copy the seven `.woff2` files from `docs/ui-redesign/fonts/`
  to `frontend/static/fonts/` (create `static/`), and the two licence files beside them. The
  `@font-face` rules are at the top of `tokens.css`. Inter is the text face, Space Grotesk is
  for page titles, card titles and large numbers. Both are under the SIL Open Font License.
  The mockup `.html` files load the fonts from Google; the app must not.
- The files hold Latin letters only. Text in another script, and a few symbols, fall back to
  the system font, which is fine. Do not use the characters ✓ or → as icons: use `Icon`.
- Body text is 15 px (it is 17 px today). See Open questions, 1.
- The accent colour appears only in the sidebar. Primary buttons in the page are ink black.
- A status is never shown by colour alone: every badge has a dot or an icon and a word.
- Focus: `outline: var(--focus); outline-offset: 2px` on `:focus-visible` for every link,
  button, input, tab and switch.

## Component layers

```
frontend/src/lib/components/
  ui/        atoms and molecules. They know nothing about videos, recipes or money:
             they take plain props and snippets. No api calls, no app types.
  shell/     the frame around every page: AppShell, Sidebar, MakeVideoDialog, HelpDrawer.
  *.svelte   organisms: one feature each (a video's plan, the API keys card). They may
             call the api and use app types. These stay where they are today.
frontend/src/routes/    pages: load data, pick the organisms, hold page state.
```

Rules
- **An atom that is only styling is a CSS class in `app.css`, not a component**: `.card`,
  `.stack`, `.row`, `.muted`, `.table-scroll`, `table.data`, and the styling of `input`,
  `select` and `textarea`. They exist today; R1 restyles them with the tokens.
- An atom or molecule becomes a component when it has markup or behaviour of its own.
- A lower layer never imports a higher one. `ui/` imports nothing from the app except other
  `ui/` files and `lib/icons.ts`.
- Files stay under 250 lines. A page that grows past that splits off an organism.
- Logic that can be tested without a browser lives in `lib/*.ts`, not in a component.

### Atoms (`ui/`)

| Component | Props | Used by |
|---|---|---|
| `Button` | `variant: 'primary' \| 'secondary' \| 'danger' \| 'link'`, `size: 'lg' \| 'md' \| 'sm' \| 'xs'`, `href?` (renders `<a>`), `icon?`, `disabled`, `type`, `onclick`, children | every page |
| `Icon` | `name`, `size = 18`, `weight = 1.8`; paths in `lib/icons.ts` from `reference/icons.md` | Sidebar, Badge, Button, Notice, breadcrumbs |
| `Badge` | `tone: 'needs' \| 'busy' \| 'ok' \| 'bad' \| 'neutral'`, `mark: 'dot' \| icon name \| 'none'`, children | `StatusBadge`, recipe state, key state, asset state, lesson source |
| `Switch` | `checked`, `onchange(next)`, `labelledby` or `label`, `disabled`, `size: 'md' \| 'sm'`, `dark?` | practice mode (sidebar and Settings), update by itself, lesson in use, asset used in new videos, smooth scenes, choose who speaks |
| `Meter` | `value`, `max`, `size: 'sm' \| 'md' \| 'lg'` (6, 8, 10 px), `tone: 'ink' \| 'accent'`, `label` (for screen readers) | sidebar budget, month cards, `BarList`, watched columns, Analytics by recipe |
| `Thumb` | `src?`, `alt`, `ratio: '9/16' \| '3/4' \| '4/3'`, `width`, `play?`, `duration?`; shows a plain block when `src` is missing or fails to load | Home, Videos table, video page, scene rows, recipe cast, wizard |
| `Money` | `usd` (exists, unchanged) | every money figure |

### Molecules (`ui/`)

| Component | What it is | Used by |
|---|---|---|
| `PageHeader` | optional breadcrumb, `h1`, one-line lede, `actions` snippet on the right | every page |
| `Tabs` | underline tabs: `items: {id, label}[]`, `selected`, `onselect(id)`; `role="tablist"`, arrow keys move, Home and End jump | Settings, video page |
| `Stepper` | numbered step cards: `steps: {id, label, note, state: 'done' \| 'current' \| 'todo'}[]`, `direction: 'row' \| 'column'`, `onselect(id)` | recipe form (row), setup guide (column) |
| `StepTrack` | a row of thin segments with a word under each: `steps: {label, state: 'done' \| 'current' \| 'stopped' \| 'todo', fill?: 0–1}[]`, `onselect?` (segments are buttons only when given) | Home "Being made now", video page header, character and setting maker |
| `PillGroup` | pressed-state pills in a row: `items: {id, label, count?}[]`, `selected`, `onselect` | Videos status filter, Lessons recipe filter, recipe presets |
| `RadioCards` | `role="radiogroup"` of full-width choices with a title, a note and an optional right-hand value | Make a video dialog, "Who speaks?" |
| `Field` | exists. Label, control, and now `hint` (one short line, always shown) beside the existing `help` (the longer text behind "What is this?") | every form |
| `SettingRow` | label and hint on the left, the control on the right; wraps to two lines when narrow | Settings (every row), recipe form switches, App updates |
| `InputAffix` | an input with a fixed word before or after it inside the same box: `$`, `days`, `GB`, `seconds` | Settings, recipe form, setup guide budget |
| `StatTile` | small label, large value, optional line under it | Analytics, video "Viewer numbers" |
| `KeyValueList` | rows of name on the left, value on the right, hairline between | Home month card, Money spent month card, recipe "at a glance", published video facts, wizard "so far", Make a video dialog |
| `Notice` | `tone: 'ok' \| 'warn' \| 'error' \| 'info'`, icon, children. Replaces the `.notice` and `.error-box` classes | every page's messages, over-budget warning, practice notice |
| `Dialog` | a native `<dialog>` opened with `showModal()`: title, body snippet, footer snippet, `onclose` | `MakeVideoDialog`, `ConfirmDialog` |
| `ConfirmDialog` | `Dialog` with a sentence, optional `children` (the reject reason box), a confirm button and Cancel. Replaces all five `confirm()` calls | delete video, delete recipe, delete lesson, delete character or setting, publish as it is, reject from Home, practice mode off |
| `BarList` | exists. Rows of label, `Meter`, `Money`; restyled, API unchanged | Money spent by step and by recipe, cost per video, video Cost tab |
| `LineChart` | hand-written SVG: `series: {label, color, points: {x: string, y: number}[]}[]`, `xLabels`, `summary` (the screen-reader sentence). Scales from `lib/chart.ts`. Legend above when there is more than one series; value written at the end of each line | Analytics (three series), video "Viewer numbers" (one series) |

Not shared, on purpose: the column chart on Money spent has one user, so it is markup inside
`CostsByDay.svelte` using the same `lib/chart.ts` helpers.

### Organisms

New or changed. "Exists" means the file is there today and is restyled with the new atoms,
keeping its props and behaviour unless stated.

| File | Change |
|---|---|
| `shell/AppShell.svelte` | New. Sidebar beside `<main>`; below 860 px a top bar and a slide-in menu. Used by `routes/+layout.svelte` |
| `shell/Sidebar.svelte` | New. See "The shell" |
| `shell/MakeVideoDialog.svelte` | New. Mockup `make-video-popover` |
| `shell/HelpDrawer.svelte` | Exists (moves from `components/`). Right-hand drawer 440 px wide. Mockup `help-drawer` |
| `StatusBadge.svelte` | Exists. Now a thin map from status to `Badge` tone and mark; the "Practice complete" rule stays |
| `NeedsYouCard.svelte`, `InProgressRow.svelte` | New, from the Home page |
| `MonthSpend.svelte` | New. The month figure, meter and rows; `detail` adds the cap and cost-per-view rows. Home and Money spent |
| `SystemChecks.svelte` | Exists |
| `VideoDecision.svelte`, `VideoStopped.svelte`, `VideoFeedback.svelte`, `VideoLessons.svelte` | New, lifted out of `routes/videos/[id]/+page.svelte` (478 lines today) |
| `VideoPlan.svelte`, `VideoReview.svelte`, `VideoCosts.svelte` | Exist |
| `VideoNumbers.svelte` | Exists. Becomes six `StatTile`s, a `LineChart` and the check-by-check table |
| `VideoCard.svelte` | Deleted in R5 once nothing uses it |
| `RecipeCard.svelte` | New, from the recipes list |
| `RecipeForm.svelte` + `recipe-form/Step{Start,Idea,Look,Length,Schedule}.svelte`, `EstimateCard.svelte` | Replaces `PipelineForm.svelte` (373 lines). Same `bind:value`, `busy`, `onSubmit`; adds `mode: 'new' \| 'edit'` |
| `VoiceStyle.svelte`, `CharactersAndSettings.svelte` | Exist |
| `AssetWizard.svelte`, `WizardStep.svelte`, `ChoiceChips.svelte`, `PicturePart.svelte`, `VoicePart.svelte`, `AssetDoneCard.svelte` | Exist. Flow and `assetSteps.ts` unchanged. New `AssetSoFar.svelte` side panel |
| `CostsByDay.svelte`, `LessonRow.svelte` | New |
| `YoutubeConnect.svelte`, `ApiKeys.svelte`, `MediaChoices.svelte`, `AppUpdates.svelte` | Exist. Rows become `SettingRow` |

## The shell

Mockup: the left column of every screen. `routes/+layout.svelte` renders
`AppShell` → `Sidebar` + the page. The two banners in today's layout move into the sidebar.

Sidebar, top to bottom
1. Brand mark and "Shortsmith", linking to `/`.
2. **Make a video** (accent button) opens `MakeVideoDialog`. With no recipes it is a link to
   `/pipelines/new` instead.
3. Home `/` · Recipes `/pipelines` · Videos `/videos` with the Needs-you count · Analytics
   `/analytics` · Money spent `/costs` · Lessons `/insights`. `aria-current="page"` as today.
4. Settings `/settings` · Help (a button; opens the drawer; shows the `?` key hint) · Setup
   guide `/setup`, shown only while `Settings.onboarding_done` is false.
5. At the bottom: "A new version is ready" linking to
   `/settings?tab=app-updates&highlight=app-updates` when `GET /updates` says so (today's
   rule, today's 15-minute check) · "This month $X of $Y" with a `Meter`, linking to `/costs` ·
   the practice-mode row.

Practice-mode row. Off: "Practice mode" and an off `Switch`. On: the row turns yellow,
reads "Practice mode is on", and the switch is on (mockup `setup-guide--4-budget`). Turning
it **on** saves at once. Turning it **off** opens a `ConfirmDialog`: "Turn practice mode off?
New videos will use real clips and cost real money." Both send
`PUT /settings {practice_mode}` (the route already takes a partial body, as `AppUpdates`
does) and then call `setPractice()` in `lib/practice.svelte.ts`. This row
replaces the yellow banner; nothing else about practice mode changes.

Shared numbers. New `lib/shell.svelte.ts`, the same pattern as `practice.svelte.ts`:
`shellState = $state({ needsYou: 0, month: null, onboardingDone: true })` and
`refreshShell()`, which reads `GET /videos?status=awaiting_approval` (count),
`GET /costs/summary` (`month`) and `GET /settings`. The layout calls it on mount and every
30 seconds; a page calls it after approving, rejecting or starting a video.

`MakeVideoDialog`: `RadioCards` of the recipes (`GET /pipelines`), each with "About N seconds
· size" and the estimate from `fetchEstimate()`; a `KeyValueList` with "Left in this month's
budget" (`month.budget_usd − month.spent_usd`, never below 0) and "Most one video can spend"
(`Settings.per_video_cap_usd`); the sentence about what happens next; Cancel and "Make a video
now" (`POST /pipelines/{id}/run {count: 1, is_test: false}`). On success: close, show the
existing "Your video has been started" notice on the current page, `refreshShell()`. In
practice mode it shows today's practice sentence from the Home page.

## Tabs, steps and "Show me"

- **The address holds the tab or step**: `/settings?tab=api-keys`, `/videos/7?tab=cost`,
  `/pipelines/new?step=length`, `/setup?step=4`. Change it with
  `goto(url, { replaceState: true, noScroll: true, keepFocus: true })`. A reload, the back
  button and a pasted link all land on the same tab. An unknown or missing value means the
  default tab.
- **Only the selected panel is rendered.** Form values live in the page's `$state`, not in the
  inputs, so switching tabs loses nothing.
- **Saving checks every step, not only the visible one.** Because hidden fields are not in
  the page, the browser's own "required" check cannot see them. `firstInvalidStep(form)` finds
  the first missing or out-of-range field; the form jumps to that step, focuses the field and
  shows one plain sentence.
- **"Show me" still works.** When the address has `highlight=<id>` and no `tab` or `step`,
  the page looks the id up and selects the tab or step that holds it before the layout's
  pulse runs (the layout already waits 150 ms). The lookups are plain maps in `lib/`:

| Page | Help highlight ids → tab or step |
|---|---|
| `/settings` | `setting-monthly-budget`, `setting-per-video-cap`, `setting-practice-mode` → `money` · `youtube-connect` → `youtube` · `api-keys` → `api-keys` · `setting-retention-days`, `setting-max-storage` → `storage` · `advanced-settings`, `media-choices` → `advanced` · `app-updates` → `app-updates` |
| `/pipelines/new` | `field-presets`, `field-describe` → `start` · `field-name`, `field-niche`, `field-objective`, `field-audience`, `field-region-notes` → `idea` · `field-genre`, `field-art-style`, `field-voice-style` → `look` · `field-target-seconds`, `field-keyframes` → `length` · `field-every-days`, `field-approval-mode`, `field-visibility`, `field-extra-notes` → `schedule` · `field-estimate` → always visible |
| `/`, `/costs`, `/insights`, `/pipelines`, `/videos`, `/setup` | no tabs: `needs-you`, `system-check`, `costs-month`, `costs-by-stage`, `lessons`, `recipes-list`, `videos-list`, `setup-steps` keep their ids on the matching section |
| `/analytics` | `performance` (moved here from `/insights`) |

Every `id` in today's pages stays on the matching element (the full list is the output of
`grep -rhoE 'id="[a-z0-9-]+"' frontend/src`), because tests, help articles and the reviewer's
walks use them.

## Screens

Each entry: route · mockup · what it loads · what is on it. Layout, spacing and wording come
from the mockup; this section says where the data comes from and what is not in the picture.

### Home — `/` · `home`

Loads: `GET /videos` (every 5 s) · `GET /pipelines` · `GET /costs/summary?start=2000-01-01`
(all-time `by_video`, and `month`) · `GET /status` once · `GET /videos/{id}` for a video in
`generating` only (clip counts).

- Header chip: "Everything is working" (green dot) when every check is ok, else "N things need
  attention" (red). It links to `#system-check`.
- If `onboarding_done` is false: today's "New here? Finish setting up" card, first.
- **Needs you** (`id="needs-you"`): one `NeedsYouCard` per `awaiting_approval` video.
  `Thumb` from `/api/media/videos/{id}/thumb.png`; recipe name; `timeAgo`; title; `plan.hook`;
  "Quality N out of 10" from `review.score`; cost from `by_video`. **Approve** uses the video
  page's label and message rules. **Reject** opens a `ConfirmDialog` with the optional reason
  box. The thumbnail and title link to the video page. Empty: today's sentence.
- **Being made now** (`id="in-progress"`): one `InProgressRow` per video whose status is in
  `IN_PROGRESS`. `StepTrack` from `videoSteps(video)`; the line above it is
  `statusLabel(status)`, plus "· N of M done" while `generating` (clips with a `file` ÷ all
  clips); "spent so far" from `by_video`.
- Right column: `MonthSpend` (`id="month-spend"`) and `SystemChecks` (`id="system-check"`).

### Videos — `/videos` · `videos`

Loads: `GET /videos` (every 5 s, **no query filters**: the page filters in the browser so the
pills can show counts) · `GET /pipelines` · `GET /costs/summary?start=2000-01-01` ·
`GET /insights` (views and watched for published videos).

- `PillGroup`: All · Needs you · Being made · Published · Stopped · Rejected, each with its
  count; Archived appears only when there is one. Groups come from `groupOf(status)`.
- Search (title contains, case-insensitive), recipe select, sort select (`sortVideos`).
- Table (`id="videos-list"` on the scroll box). Columns: Video (`Thumb` 36 px, title, recipe
  name; today's "Test video" and "Practice" chips beside the title; for a stopped video
  "stopped while <status label of `failed_status`>") · Status (`StatusBadge`; while
  `generating`, add "· N of M" only if the count is already loaded) · Quality · Cost · Views ·
  Watched · Started · action.
- Action by group: Needs you → "Watch and decide" (link) · Stopped → "Retry"
  (`POST /videos/{id}/retry`, then reload) · others → "Open".
- A dash (—) where a value does not exist yet. Empty and error states: today's sentences.

### One video — `/videos/[id]` · `video-review--*`, `video-published--*`

Loads: `GET /videos/{id}` (every 5 s) · `GET /pipelines/{pipeline_id}` · `GET /settings` ·
for a published video `GET /insights?pipeline_id=` (its lessons).

- Header: breadcrumb, title, recipe link, started or published time, YouTube link when it is
  really on YouTube, `StatusBadge`. Under it a `StepTrack` from `videoSteps(video)`, hidden
  when the status is `published` or `archived`. The practice notice stays, as a `Notice`.
- Left column, always there: the player and thumbnail with today's rules (`showPlayer`,
  "files were cleaned up", "not ready yet"). For a published video, a `KeyValueList`:
  Quality check, Cost, Cost per view (cost ÷ latest views; left out while views are 0).
- Right column: `Tabs` from `videoTabs(video)`:

| Status | First tab | Then |
|---|---|---|
| `awaiting_approval` | **Decide** — `VideoDecision` (ids `approve-video`, `reject-video`, `input-reject-reason`) and `VideoReview` | Plan and scenes · Cost · Your feedback |
| `failed` | **Why it stopped** — `VideoStopped`: the error, Retry (`retry-video`), "Publish as it is" when today's rule allows it (`publish-as-is-video`), today's two explanations. Not in the mockups: build it like the Decide card | Plan and scenes · Cost · Your feedback |
| `published` with a real YouTube id | **Viewer numbers** — `VideoNumbers` and `VideoLessons` | Plan and scenes · Cost · Your feedback |
| anything else | **Plan and scenes** | Cost · Your feedback |

- Plan and scenes: `VideoPlan`. When the first tab is not Decide, `VideoReview` sits above the
  plan. Scene rows show start picture → end picture and the clip as in the mockup; a clip
  flagged for a remake gets the tinted row and "Made again once".
- Cost (`id="video-cost"`): `VideoCosts`. Keep today's table of every charge under the bars
  (the mockup shows only the bars).
- Your feedback (`id="video-feedback"`): `VideoFeedback`. Delete moves here, behind a
  `ConfirmDialog`.
- Viewer numbers: tiles from the latest snapshot: Views, Watched (`avg_view_percent`), Likes,
  Comments, Shares, New subscribers (`subscribers_gained`); a missing value reads "Not yet
  known". `LineChart` with one point per checkpoint reached and the next checkpoint as an
  empty tick. The table lists each checkpoint (`checkpointWords`), then one muted row for the
  next one. `VideoLessons` lists lessons whose `video_id` is this video, with their source
  chip, and links to `/insights`. With no snapshot yet: one sentence, "Numbers appear here an
  hour after publishing."

### Recipes — `/pipelines` · `recipes`

Loads `GET /pipelines`. One `RecipeCard` each (`id="recipes-list"` on the grid): state badge
(Running on schedule / Paused / Schedule not started, today's rule), name, `niche`, four
facts (schedule, length and size, approval, last started), "Make a video now", "Open", and
Pause or "Start the schedule" (the detail page's call: `PUT /pipelines/{id}` with the recipe's
own fields and `active` flipped). Empty state: today's card.

### One recipe — `/pipelines/[id]` · `recipe`

Loads what it loads today. Header with the state badge, "Change this recipe" (link to
`/pipelines/[id]/edit`) and Pause or Start. Left: schedule card with the monthly estimate
(`id="schedule"`), `CharactersAndSettings`, the recipe's videos as compact rows (title,
`StatusBadge`, time; link "See all in Videos"). Right: "Make videos from this recipe"
(`make-video-now`, `make-test-batch`, `input-test-count`), "The recipe at a glance"
(`KeyValueList`), Delete (`delete-recipe`, behind a `ConfirmDialog`).

### Create or change a recipe — `/pipelines/new`, `/pipelines/[id]/edit` · `recipe-new--*`

One `RecipeForm` for both. Loads `GET /presets`, `GET /settings` (budget), and for edit the
recipe. Saves with `POST /pipelines` or `PUT /pipelines/{id}`; `?from=setup` behaves as today.

| Step (`?step=`) | Fields (ids unchanged: `field-…`, `input-…`) |
|---|---|
| `start` — new only | ready-made recipes as a `PillGroup` (Educational, Animals, Comedy, Motivation, Facts, Blank), the one-line summary of the picked preset, "describe it in a sentence" (`POST /pipelines/suggest`) |
| `idea` | name, niche, objective, audience, region_notes |
| `look` | genre, art_style, and `VoiceStyle` (switch, narrator or characters, narrator name and sound) |
| `length` | target_seconds, video_resolution, keyframes ("Smooth scenes"), clip_seconds, clip_buffer_pct |
| `schedule` | every_days, videos_per_run, approval_mode, auto_approve_score (only when "on its own"), visibility, extra_notes |

- `Stepper` across the top; each card's note is a live summary from `stepSummaries(form)`
  ("30 seconds, 1080p"). A step is `done` when it comes before the current one.
- Footer inside the card: Back, "Step N of 5", "Next: <name>". On the last step the right
  button is "Save recipe".
- `EstimateCard` on the right, always visible (`id="field-estimate"`): per video, per month,
  the over-budget `Notice` (today's rule and sentence), "Save recipe", and the "saved paused"
  sentence. Saving is allowed from any step.
- Edit mode starts at `idea`, has four steps and says "Save changes".

### Character and setting maker — `…/assets/new`, `…/assets/[assetId]` · `character-wizard--*`

`AssetWizard` keeps its screens, order, auto-advance and prices. Added around it:
- `StepTrack` on top with one segment per `step` number in `assetSteps.SCREENS`. Labels:
  character → Who, Like, What, Age, Looks, Outfit, Voice, Done; setting → Place, When, Mood,
  Picture, Done. Clicking a segment goes to that step's first screen. While creating, only
  steps already reached can be clicked; when changing a saved one, any.
- `AssetSoFar` on the right: the picture once made, and one row per answered step.
- The mockups show the pick screens only. The "make the picture", "make the voice" and
  finished screens keep today's content in the new card style.

### Analytics — `/analytics` (new) · `analytics`

Loads `GET /insights?pipeline_id=` (with the new fields, see Backend) and `GET /pipelines`.
- Recipe select in the header (as Lessons has today).
- Four `StatTile`s from `totals(rows)`: Views (sum) · How much watched (mean of the known
  `avg_view_percent`) · New subscribers (sum of the known values) · Cost per view (sum of
  `cost_usd` ÷ sum of views; "Not known yet" while views are 0).
- "How quickly views arrive": `LineChart`, one line for each of the three most recently
  published videos, from their `snapshots`. Colours `--series-1..3` in that order.
- "By recipe": `byRecipe(rows, pipelines)`: published count, views with a `Meter`, mean
  watched.
- "How published videos did" (`id="performance"`): the table in the mockup; the title links
  to the video. Empty state: today's sentence from the Lessons page. Footnote as in the mockup.

### Money spent — `/costs` · `money-spent`

Loads `GET /costs/summary` (this month), `GET /videos` (titles and dates, as today),
`GET /settings` (the cap). `MonthSpend` with `detail` (`id="costs-month"`); `CostsByDay`;
"Where the money goes, by step" (`id="costs-by-stage"`, with today's practice-mode sentence);
"By recipe" (`id="costs-by-recipe"`); "Cost per video" as a table with a `Meter` per row.
`CostsByDay` draws one column per day **of this month so far** from `by_day` (days without
spending are empty), labels the tallest column, and marks the first day, every fifth day and
today on the axis. The mockup says "last 14 days"; the month is what the data covers.

### Lessons — `/insights` · `lessons`

Loads `GET /insights?pipeline_id=` and `GET /pipelines`. `PillGroup` for the recipe. Lessons
grouped by recipe (`id="lessons"` on the list), each group headed "N of 10 in use". A
`LessonRow` is the sentence, a source `Badge` ("From your words" / "From viewer numbers"),
"learned <time ago>", a link to the video it came from when `video_id` is set, a `Switch`
(`PUT /lessons/{id}`; the server's "Ten lessons are already on" sentence is shown as it is)
and a delete button (`ConfirmDialog`, `DELETE /lessons/{id}`). The table of published videos
is gone from this page: it lives on Analytics.

### Settings — `/settings` · `settings--*`

`Tabs`; the default is `money`. Each tab is one card.

| Tab (`?tab=`) | Content | ids kept |
|---|---|---|
| `money` | Monthly budget, Most one video may cost, Practice mode | `setting-monthly-budget`, `setting-per-video-cap`, `setting-practice-mode` |
| `youtube` | `YoutubeConnect showDisconnect` | `youtube`, `youtube-connect` |
| `api-keys` | `ApiKeys` | `api-keys` |
| `storage` | Keep video files for … days, Most room videos may take up | `setting-retention-days`, `setting-max-storage` |
| `advanced` | `MediaChoices`, then the four wording steps with model name and effort | `advanced-settings`, `media-choices` |
| `app-updates` | `AppUpdates` | `app-updates` |

`money`, `storage` and `advanced` share today's one settings form and each shows "Save
settings", which saves the whole form (`PUT /settings`). API keys, YouTube and App updates
save by themselves, as today. "Reopen the setup guide" stays under the card.

### Setup guide — `/setup` · `setup-guide--*`

Today's five steps, checks and buttons. The step list (`id="setup-steps"`) becomes a column
`Stepper` on the left with today's states (Done, Skipped, You are here, To do); the current
step's content is the card on the right; Back, "Skip this step" and Next or "Finish and go
home" sit in the card's footer. `?step=1..5`.

### Help drawer — `help-drawer`

`HelpDrawer` keeps its search, "Show me", "Show more" and "Ask the assistant". New look only:
a 440 px panel on the right over a dimmed page, article titles as rows that open in place, the
ask box in a sunken card at the bottom. Ids `help-search`, `help-ask-section`, `help-ask` stay.

## Backend

One change, in `app/api/insights.py`. Each row of `videos` in `GET /insights` gains:

```
pipeline_id          int
shares               int | null      from the latest snapshot
subscribers_gained   int | null      from the latest snapshot
snapshots            [{checkpoint_hours, views, avg_view_percent}]
                     one entry per checkpoint the video has reached, lowest first;
                     when a checkpoint has two rows, the newest wins
```

Nothing is removed or renamed, practice uploads are still left out (`is_on_youtube`), and no
other route changes. `frontend/src/lib/types.ts`: `InsightVideo` gains the same four fields.
`docs/02-architecture.md`: update the `GET /insights` line.

Everything else the screens need is already served: per-video cost from
`/costs/summary?start=2000-01-01` (`by_video`), clip counts and snapshots from
`/videos/{id}`, estimates from `/costs/estimate`.

## Small screens

The mockups are 1440 px wide. The app must stay usable at 375 px (architecture rule).
- **Below 860 px** the sidebar becomes a top bar: brand mark, the Needs-you count, the
  practice-on marker and a Menu button. Menu opens the same sidebar as a slide-in panel over
  the page (focus moves into it; Escape and a tap outside close it; it closes on navigation).
- Page padding is 16 px. Two-column pages stack: the main column first, then the side column.
  On the video page the player comes first at up to 320 px wide, centred.
- `Tabs` scroll sideways in one row. `Stepper` (row) wraps to two cards a row, then one.
  `StepTrack` labels shrink to 12 px; below 420 px only the current label shows.
- Tables keep their columns and scroll sideways inside `.table-scroll`.
- Buttons and inputs are at least 44 px tall on touch screens (`@media (pointer: coarse)`).

## Accessibility

- Real elements: `<button>`, `<a href>`, `<label for>`, `<table>` with `<th scope>`,
  `<dialog>`. No click handlers on `div` or `span`.
- `Tabs`: `tablist` / `tab` / `tabpanel`, `aria-selected`, roving `tabindex`. `Switch`:
  `role="switch"`, `aria-checked`, named by its label. `RadioCards`: `radiogroup` / `radio`,
  arrow keys. `PillGroup`: buttons with `aria-pressed`. `Stepper`: `aria-current="step"`.
- Charts: `role="img"` with a one-sentence `aria-label` that states the figures, and the same
  numbers in a table on the page. Text in a chart uses ink colours, never the line colour.
- Text contrast is at least 4.5:1 (the tokens were chosen for it). Do not lighten
  `--ink-muted`.
- `prefers-reduced-motion`: no slide for the menu or drawer; the highlight keeps today's rule.
- The `?` key, Escape to close, and focus returning to the opener all keep working.

## Where the build differs from the mockups

The plan wins in each case.
1. All data in the mockups is sample data; placeholders stand in for media.
2. Fonts come from `frontend/static/fonts/`, not Google.
3. Not drawn, but required: loading, empty and error states (today's sentences in the new
   `Notice`); the "New here?" card on Home; the "new version" row in the sidebar; the
   practice-on look of the sidebar on every page (drawn once, on the setup guide); the "Why it
   stopped" tab; the table of charges under the Cost bars; "Test video" and "Practice" chips;
   the `auto_approve_score` field; the picture, voice and finished screens of the maker; the
   "What is this?" help on each field; every small-screen layout.
4. Money spent "By day" shows this month, not the last 14 days.
5. The check mark in step circles and picked chips is the `check` icon, not a character.
6. Settings tabs each have their own address; the mockup files show one tab per file.
7. The Home mockup has no stopped videos. Home keeps today's rule: only videos waiting for
   approval are under "Needs you".

## Help articles and docs

- `help_articles.json`: `viewer-numbers` gets `pages` `["/analytics", "/videos/[id]"]` and
  `show_me {href: "/analytics", highlight: "performance"}`. `help-everywhere`: "The Help
  button at the top of every page" becomes "Help, in the menu on the left". Any article or
  field help that says a yellow banner shows in practice mode says instead that the menu on
  the left shows "Practice mode is on" in yellow. Add `/analytics` to the `pages` of articles
  about viewer numbers and lessons. Search the file for "banner", "top of", "Menu" and "scroll"
  and fix what no longer matches.
- `docs/02-architecture.md`, Frontend section: the routes line (add `/analytics`,
  `/pipelines/[id]/edit`); replace the "handful of shared components" bullet with the three
  layers and their rules; "no chart library — bars are CSS" becomes "no chart library —
  charts are hand-written SVG"; add `lib/shell.svelte.ts`; the type-size sentence.
- `README.md` needs no change.

## Tests (few, behavioural; vitest for pure logic, as the architecture says)

New `lib` modules and what the tester pins down. No component tests, no browser tests.

- `videoSteps.ts` — `videoSteps(video)` returns five states. Every status is covered:
  `queued` → current at Plan; `generating`, `reviewing`, `awaiting_approval`; `approved` and
  `publishing` → current at Publish; `published` → all done; `failed` → `stopped` at the step
  of `failed_status`, earlier steps done; `rejected` → stopped at Your OK; `archived` → null.
- `videoRows.ts` — `groupOf(status)` for all ten statuses; `countByGroup`; `videoRows` joins
  recipe name, cost and views, and leaves `null` where there is none; `filterRows` by group,
  recipe and search; the "stopped while …" note.
- `videoTabs.ts` — the tab list for each row of the table above; a practice upload
  (`youtube_id` starting `practice-`) gets no Viewer numbers tab; an unknown `?tab` falls back
  to the first.
- `viewerNumbers.ts` — one entry per checkpoint with the newest row winning; latest snapshot;
  next checkpoint from `1, 6, 24, 48, 72, 168, 672`, and none after the last;
  `checkpointWords` (moved from `VideoNumbers.svelte`).
- `chart.ts` — `niceMax` (2310 → 2500, 7.93 → 8, 0 → 1); five evenly spaced ticks; x positions
  for 1, 2 and 6 points; y for 0 and for the maximum; no NaN for empty data.
- `analytics.ts` — `totals` ignores nulls and returns null (not 0, not NaN) when nothing is
  known; `byRecipe` groups and names; `recentSeries` takes the three newest by `published_at`.
- `recipeSteps.ts` — every `field-…` id in the recipe form maps to a step; every
  `/pipelines/new` highlight in `help_articles.json` maps to a step (the test reads the JSON);
  `firstInvalidStep` finds an empty name, a length outside 15–60 and a clip length outside
  its range, and returns null for each preset as served by `/presets`; `stepSummaries`.
- `settingsTabs.ts` — every `/settings` highlight in `help_articles.json` maps to a tab
  (reads the JSON); unknown ids give the default tab.
- Backend, `tests/test_insights.py`: a published video's row carries `pipeline_id`, `shares`,
  `subscribers_gained` and `snapshots` in checkpoint order; two rows for one checkpoint give
  one entry, the newest; a practice upload is still absent; an unpublished video is absent.
- All existing tests stay green. A test that pins old wording changed by this plan is the
  tester's to update, not the coder's.

Looks are checked by eye, not by test: the reviewer's walk compares each screen with its
mockup `.png` at 1440 px and at 390 px wide.

## Execution — for the manager

Same loop as `docs/03-execution.md` and `CLAUDE.md` (tester writes the tests first, coder
makes them pass, a separate reviewer reads the diff, one fix round, local commit, nothing
pushed). Use the worker templates in `CLAUDE.md` unless the owner has said otherwise that
day; record the choice under Manager decisions.

- **Contract first.** Check every file path, prop, route and field named above against the
  code, and write differences under Manager decisions before any tester starts. Commit this
  plan and the `docs/ui-redesign/` folder first: `Plan: UI redesign`.
- **Five sprints, in order.** Each leaves the app working and reasonable to look at, because
  `pnpm build` swaps the owner's live pages at once.
- **Gates, every sprint:** `cd frontend && pnpm test && pnpm check && pnpm build`. R4 also
  `cd backend && uv run pytest -q`.
- **Walks:** the reviewer walks the sprint's screens on the practice server
  (`PRACTICE_PORT=8486`, run by the manager as an hc terminal) with the mockup `.png` open
  beside the browser, at 1440 px and at 390 px, and by keyboard only for one pass. No paid
  calls: the practice server cannot make one.

**R1 — Foundation and shell.** Tokens, fonts, atoms, molecules, shell. No page is redesigned
yet, but every page sits in the new shell and the old classes (`.card`, `.btn`, `.badge`,
`.notice`, `.error-box`, inputs, `table.data`) are restyled with the tokens so nothing looks
broken.
- Scope: `frontend/static/fonts/*` · `src/app.css` · `src/lib/icons.ts` ·
  `src/lib/components/ui/*` (all atoms and molecules above; `Field`, `Money` and `BarList`
  move in) · `src/lib/components/shell/*` · `src/lib/shell.svelte.ts` · `src/lib/chart.ts` ·
  `src/routes/+layout.svelte` · the five `confirm()` call sites (swap to `ConfirmDialog`).
- Tests: `chart.ts`. Check with `curl` that `/fonts/inter-latin-400-normal.woff2` is served
  as a font and not as the page fallback.
- Walk: every route loads inside the shell; sidebar links, the Needs-you count, the budget
  meter, the practice switch both ways (with the confirmation), Make a video, Help and the `?`
  key; the menu at 390 px.

**R2 — Videos.** Home, Videos, one video (both states, all tabs).
- Scope: `routes/+page.svelte`, `routes/videos/+page.svelte`,
  `routes/videos/[id]/+page.svelte`, the Home and video organisms listed above,
  `lib/{videoSteps,videoRows,videoTabs,viewerNumbers}.ts`.
- Tests: those four modules.
- Walk: run a practice video from Make a video and follow it across Home, Videos and its own
  page through every status to approval; reject one from Home with a reason; retry a stopped
  one from the table; each tab's address survives a reload.

**R3 — Recipes.** Recipes list, one recipe, the recipe form (new and edit), the maker.
- Scope: `routes/pipelines/**`, `RecipeCard`, `RecipeForm` and `recipe-form/*`,
  `EstimateCard`, `VoiceStyle`, `CharactersAndSettings`, the six maker components,
  `AssetSoFar`, `lib/recipeSteps.ts`. Delete `PipelineForm.svelte`.
- Tests: `recipeSteps.ts`.
- Walk: create a recipe from a preset, from a sentence and blank; save from step 2 with step
  4 invalid and land on the right field; edit a recipe; each `field-…` "Show me" in Help opens
  the right step and pulses; make a character and a setting end to end in practice mode.

**R4 — Money, learning, settings.** Backend field additions, Analytics, Money spent, Lessons,
Settings, Setup guide, help articles, docs.
- Scope: `backend/app/api/insights.py`, `backend/tests/test_insights.py`,
  `backend/app/help_articles.json` · `routes/analytics/+page.svelte` (new),
  `routes/{costs,insights,settings,setup}/+page.svelte`, `MonthSpend`, `CostsByDay`,
  `LessonRow`, the four settings organisms, `lib/{analytics,settingsTabs}.ts`, `lib/types.ts`
  · `docs/02-architecture.md`.
- Tests: the two modules and the backend rows.
- Walk: every Settings tab saves and survives a reload; each `/settings` "Show me" opens the
  right tab; switch a lesson off and on, hit the ten-lesson sentence, delete one; the setup
  guide start to finish; Analytics with no videos, and with the practice server's seeded
  published videos if it has any (if it has none, the manager seeds two with snapshots in the
  temp database and says so in the report).

**R5 — Small screens, keyboard, clean-up.**
- Scope: any file above, for layout at 375–860 px and keyboard use only; delete
  `VideoCard.svelte` and every class in `app.css` nothing uses; the final wording pass on
  `help_articles.json`.
- Walk: every screen at 390 px; every screen by keyboard; the whole set against the mockups
  one last time. Findings go to the coder once.

When finished, add a ten-line "Done" note here and report to whoever assigned the task. The
owner's app needs one restart after R4 (the route returns new fields).

## Left to the builder

Exact spacing where the mockup `.html` and the tokens differ by a pixel or two · hover and
pressed looks (the mockups show rest states only: darken or lighten by one step, never a
shadow) · the loading look (a muted "Loading…" as today is enough) · whether a tab with
unsaved changes shows a dot · the order of `Icon` names in `lib/icons.ts` · the menu's
slide direction and speed.

## Open questions for the owner (the default is built unless the owner says otherwise)

1. **Text size.** The mockups use 15 px body text; the app uses 17 px today and the
   architecture asks for "large readable type". Default: 15 px as approved in the design
   review, held in one token (`--text-base`) so it is a one-line change.
2. **Practice switch in the sidebar.** Default: a working switch that asks before turning
   practice mode off. Alternative: show the state only and link to Settings.
3. **Approve and Reject on Home.** Default: both work from Home without opening the video.
   Alternative: one "Watch and decide" button, as in the Videos table.
4. **Stopped videos on Home.** Default: not shown there (today's behaviour). Alternative: list
   them under "Needs you" with Retry.

## Manager decisions

Manager t98 (`mgr-ui`), 2026-11-29. Contract checked against the code at `8333ee8`.

**Workers.** Tester `opus-xhigh`, fresh each sprint. Reviewer a fresh Codex `sol62-xhigh` each
sprint. Coder: the owner said today "bypass muse for gpt sol 6.2 xhigh" (Muse is on its weekly
limit until 2026-11-30 ~04:00), so a sprint started before then has a Codex `sol62-xhigh`
coder; one started after uses `wonder-full-max` as `CLAUDE.md` says. A worker whose screen
shows a usage limit is replaced: coder → `opus-max`, reviewer → `opus-xhigh`; noted here.
The open questions are built with their defaults (15 px text, working sidebar switch that
asks before turning practice off, Approve and Reject on Home, no stopped videos on Home).

**The owner's live app is not a test bench.** It serves `frontend/build`, so workers never
run `pnpm build` inside `frontend/` (and never `pnpm dev`: its proxy points at the owner's
app on 8484). Self-checks and walks build a scratch copy instead, served by the practice
server through the existing `FRONTEND_DIR` setting (verified):
`sh <scratchpad>/build-ui.sh <out>` then
`cd backend && FRONTEND_DIR=<out>/build PRACTICE_PORT=<port> uv run python tests/practice_server.py`.
The manager runs 8486 for the reviewer; coders use 8487. The real `pnpm build` runs once per
sprint, at the gate, after the fix round.

**What the check found.** Everything the plan names exists as described: all "exists"
components and `lib` modules; `setPractice`, `fetchEstimate`, `timeAgo`, `statusLabel`,
`IN_PROGRESS`, `sortVideos`; the routes `GET /videos?status=`, `GET /costs/summary?start=`
(its `month` always describes the current month; no `start` means this month), partial
`PUT /settings`, `GET /updates` (`behind > 0 && !problem` = new version), `POST
/videos/{id}/publish-as-is`, `PUT|DELETE /lessons/{id}` (the "Ten lessons are already on…"
sentence is a 422 detail), `/api/media/videos/{id}/thumb.png`. Python 3.13 serves `.woff2`
as `font/woff2` through `main.py`'s catch-all, so fonts need no backend change. Differences
and the calls made:

1. `checkpointWords` is a local function in `VideoNumbers.svelte`; it moves to
   `lib/viewerNumbers.ts` as planned. `models.latest_snapshot` already means "highest
   checkpoint, newest row (higher id) on a tie"; `snapshots` uses the same tie rule.
2. The five `confirm()` calls: delete character or setting (`AssetDoneCard.svelte:59`),
   delete lesson (`insights/+page.svelte:63`), delete recipe (`pipelines/[id]/+page.svelte:158`),
   publish as it is and delete video (`videos/[id]/+page.svelte:170`, `:195`). R1 swaps them
   in place; reject-from-Home and practice-off are new uses built in R2 and R1.
3. `ui/` may import pure helpers that know no app types: `lib/icons.ts`, `lib/chart.ts`
   (`LineChart`) and `lib/format.ts` (`Money` uses `formatMoney` today). Still no api calls,
   no `lib/types.ts`, nothing from `components/` or `shell/`.
4. Ids the mockups drop or move (no help article, test or doc points at them):
   `make-video` (Home's card is gone) goes on the sidebar's "Make a video" button;
   `home-recipe` is retired with the Home select it named; `filter-stage` and
   `insights-recipe` go on the `PillGroup` that replaces each select; Analytics' recipe
   select is `analytics-recipe`. Ids stay unique: buttons repeated on the Recipes cards
   ("Make a video now", Pause, Start) get none; `pause-recipe`, `start-schedule`,
   `make-video-now` stay on the one-recipe page. `month-spend` stays on Home, `costs-month`
   on Money spent (each page's wrapper around `MonthSpend`).
5. The recipe form has seven `field-…` ids the help table does not list; they follow the
   step table: `field-narrator-name`, `field-narrator-voice` → `look`;
   `field-video-resolution`, `field-clip-seconds`, `field-clip-buffer` → `length`;
   `field-videos-per-run`, `field-auto-approve-score` → `schedule`. `field-estimate` maps to
   no step (always visible).
6. `firstInvalidStep` follows today's input rules: required name, niche, objective, audience,
   genre, art style, and narrator name when `voice_style` is `narrator`; length 15–60; clip
   length a whole number 3–15 (with Smooth scenes on, a stored value above 10 is valid and
   shown as 10, as today: presets carry 15 with `keyframes` on); leeway 0–20; every_days ≥ 1;
   videos_per_run ≥ 1; auto-approve score 1–10 only when approval is "on its own". "Blank" is
   the page's own empty form (the server serves five presets); a picked preset still goes
   through `withVoiceStyle(withSmoothScenes(…))`.
7. Tab ids on the video page follow the mockup file names: `decide`, `stopped`,
   `viewer-numbers`, `plan-and-scenes`, `cost`, `your-feedback`. `videoSteps` labels are the
   mockup's: Plan, Clips, Check, Your OK, Publish.
8. The Approve rules (label, the sentence above the buttons, the message after) are needed
   by Home's `NeedsYouCard` and the video page's `VideoDecision`, so they move, word for word,
   into one small `lib/approval.ts`; R2's tester pins today's three labels.
9. "Make a video" runs from the shell, so the shell shows the started notice above the page:
   "Your video has been started. It will appear on Home under “Being made now”." A failed
   start shows the server's sentence inside the dialog, which stays open.
10. Practice mode inside Settings stays a field of the Settings form (now a `Switch`), saved
    by "Save settings" without a second question; only the sidebar switch asks.
11. The sidebar's Analytics link arrives in R4 with the page, so no sprint links to a
    missing page (R4 may touch that one line of `Sidebar.svelte`).
12. Between the R4 commit and the owner's restart the live server still sends the old
    `/insights` rows, so the frontend treats the four new fields as possibly missing
    (no chart line, no recipe group) instead of breaking.
13. The tests that "read the JSON" import `backend/app/help_articles.json` with a static
    relative import (`resolveJsonModule` is on; there is no `@types/node` for `node:fs`).
14. Where the plan names a `lib` function but not its exact signature, the sprint's tester
    picks it and the test file is the contract.
15. The practice server starts empty, and its uploads get `practice-` ids that `/insights`
    leaves out, so for R4's Analytics walk the manager seeds two published videos with
    snapshots into its temp database.
16. Chart ticks land on round steps, as the mockups draw them, instead of always five: the
    step is a quarter of the axis top when that is round (1, 2, 2.5 or 5 × a power of ten),
    else a fifth. A 2500 axis reads 0, 500 … 2500 (not 625, 1875); an $8 axis 0, 2 … 8.
17. R2: a scene was remade when `review_rounds ≥ 1` and its clip's `prompt` differs from the
    plan's scene prompt (the backend replaces it with the reviewer's better prompt); not by
    reading the wording of a charge. `/insights` says `views: 0` before the first check, so
    the Videos table cannot tell "not checked yet" from a real 0 until R4 adds `snapshots`:
    R4's `videoRows` shows a dash when a row's `snapshots` is empty, and keeps today's value
    when the field is missing (old server).
18. R3: on a saved character or setting, a click on a step starts the change part
    (`CHANGE_PARTS`) that holds the step at that part's first screen, exactly as today's
    Change buttons do, so every answer that feeds the saved sentence is asked again (jumping
    straight to "When" rebuilt the setting from that one answer and dropped place and mood).
    "Show me" keeps today's `lib/highlight.ts` (scroll and pulse, no focus move).
19. R5 lists no tests, so it has no tester: coder, then the final walk by a fresh reviewer,
    one fix round. All five coders ran as Codex `sol62-xhigh` (each sprint started before
    Muse's reset); no worker hit a usage limit.
20. R5 moved the token block into `frontend/src/tokens.css`, imported on the first line of
    `app.css`, so both stay under 250 lines; raw colours and sizes live only in those two.

## Done (2026-11-29, R1–R5)

- Every screen in `docs/ui-redesign/mockups/` is built: the dark sidebar shell (Make a video, Needs-you
  count, budget meter, working practice switch, slide-in menu below 860 px), tabs and steps with their
  own address, and the new `/analytics` and `/pipelines/[id]/edit`. Commits 53a37fe, 7ffce02, 71c5298,
  9e7755a, ce88367 on top of the plan (290c645); nothing pushed.
- Components in three layers: 23 `ui/` atoms and molecules, 4 `shell/` parts, the organisms; no new
  dependency, fonts served from `static/fonts`, tokens in `src/tokens.css`. `PipelineForm`, `VideoCard`
  and the old banners are gone; every element id a help "Show me" uses still works.
- Backend: `GET /insights` rows gain `pipeline_id`, `shares`, `subscribers_gained`, `snapshots`.
- Gates: backend 212 passed; vitest 74 → 180 (chart, videoSteps, videoRows, videoTabs, viewerNumbers,
  approval, recipeSteps, analytics, settingsTabs); `pnpm check` 0/0; build ok.
- Workers: tester `opus-xhigh` (R1–R4), coder and a fresh reviewer Codex `sol62-xhigh` every sprint;
  38 review findings: 37 fixed (one moved to R4), 1 declined (decision 18). No usage limit hit; Codex
  showed 12% weekly left at the end. No paid call: every walk ran on practice servers with scratch builds.
- The owner's app on 8484 was started at 21:44, after R4, so it already serves the new fields: no
  restart needed, a page reload shows the final build. Open: "Show me" still does not move focus.
