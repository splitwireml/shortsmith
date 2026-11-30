# docs/15 coder assessment

Protocol: `docs/coder-assessment.md`. Manager `t11j` (`mgr-picker`) keeps this log as things happen.
Times are local (UTC+4), 2026-11-30. The assessor appends its sections below the log.

## Manager's log

Baseline before any sprint: `uv run pytest -q` 244 passed on `main` (7e5c8f6 + plan 4d649c9) and in
the M2 worktree. M1 and M2 run at the same time (Manager decision 1).

### M2: model lists (worktree `../shortsmith-m2`, branch `m2-model-lists`)

- Coder: hc template `agy-hydrogen-high` (Antigravity CLI 1.5.20, `gemini-4-hydrogen-high`, effort
  high), terminal `t11r`. Conversation id `97319985-aabd-4c99-85a0-6740373c2121` (found by the
  assessor).
- Tester `t11q` (opus-xhigh). Reviewer: (to fill).
- 02:22:30 coder launched. The agy trust dialog for the new folder held the launch task; answered
  with `hc keys t11r enter`; 02:22:49 task sent.
- Usage at start: agy header "Antigravity Starter Quota" (no % shown); footer "auto · Gemini 4
  Hydrogen · high".
- ≈02:29 agy reported "M2 implementation ready … 244 existing tests pass. Waiting for 'tests
  final'". The tester's tests were not final yet, so it had run none of them.
- ≈02:30 agy stopped: "Individual quota reached. Please upgrade your subscription to increase your
  limits. Resets in 167h38m54s." (Error ID 8349dabc-364d-42c5-80ff-68914cefffa0-111). Screen
  summary: 44+ actions (9 reads, 14 edits, 17 commands, 4 tasks of which 4 failed).
- agy's output, uncommitted (snapshot `agy-snapshot/m2-agy-code.patch` in the manager's
  scratchpad, 02:30:43): `catalog.py` 862 lines (new), `api/catalog.py` 31 (new), `config.py` +2,
  `main.py` +3, `providers/__init__.py` +1. Scope: all inside M2's files.
- **Coder switch 02:31:** Muse showed "Weekly: 99% used, resets in 1h 29m", so the plan's rule for
  both coders out applied: `opus-max` (Claude Code, `claude-opus-5-5`, effort max), terminal `t11v`,
  took over from agy's uncommitted work.
- ≈02:35 tester report: 15 tests (16 runs) in `tests/test_catalog.py`, with canned files in
  `tests/catalog/`. Against the code in the tree at that moment (agy's, plus 4 minutes of
  `t11v`), 14 passed and 2 failed: the decision-19 mixed-SKU row was priced, and a missing
  provider or kind gave 200.
- 02:35:35 "tests final" sent to `t11v`.
- 02:52:19 `t11v` first report: 260 passed (`test_catalog` 16 runs). It split agy's 862-line
  `catalog.py` into a package `app/catalog/` of 7 files, each under 125 lines, and fixed the two
  failing cases. One tester test changed outside the sprint's file: `test_api.py::
  test_no_secret_in_any_response` now sends `provider=google&kind=text`, because both are now
  required.
- 02:52:42 reviewer `t121` (`sol62-xhigh`, footer GPT-6.2-Sol xhigh) got the task, after the
  Codex hooks dialog was closed with Esc.
- 02:55 review round 1: 8 findings.
  - Real bug: 1 (a key can reach the log through an exception's repr), 2 (picture and speech
    prices shown in an unverified unit), 3 (Sunra's suggestion can come from another unit).
  - Test gaps: 4 (the endpoints query is not asserted), 5 (decisions 22–24 are not enforced),
    6 (a date bomb in the OpenAI test).
  - Complexity: 7 (seven files instead of one), 8 (canned files carry unused fields).
  - Accepted 1–6 and 8; declined 7 (decision 27). A fix round was needed; sent 02:55:37.
- ≈03:04 `t11v` fix report: 261 passed (`test_catalog` 17 runs). Fixed 1–6 and 8; the new tests
  for 1–3 failed first on the old code. The canned files went from 2,815 to 924 lines.
- 03:06 committed on the branch, then rebased on M1 (`ed0a67e`). There were conflicts in
  `providers/__init__.py` and `conftest.py`, only decision 4's shared lines. The manager took
  M1's side by hand; `config.py` merged cleanly. Gate on the rebased branch: 286 passed. Main was
  fast-forwarded.

### M1: OpenAI on its own, your own server, price store (main tree)

- Coder: hc template `agy-hydrogen-high`, terminal `t11t`. Conversation id
  `a52ece56-80eb-4884-9119-8dd3cec1dcd9` (found by the assessor).
- Tester `t11s` (opus-xhigh). Reviewer: (to fill).
- 02:23:08 coder launched with the task (folder already trusted; the task arrived).
- Usage at start: as M2 (same account).
- ≈02:30 agy stopped before any report: "Your AI credits balance is too low to continue." (Error ID
  70ccc9dc-9512-4aac-a744-92383dc756fc-140-2008). Screen summary: 90+ actions (52 reads, 30 edits,
  8 commands).
- agy's output, uncommitted (snapshot `agy-snapshot/m1-agy-code.patch`, 02:30:43): 19 files,
  +455 −131, backend and frontend. It edited `frontend/src/lib/providers.test.ts`, which was not
  off limits (only `backend/tests/` was).
- **Coder switch 02:31:** `opus-max`, terminal `t11w`, took over from agy's uncommitted work.
- ≈02:34 tester report: 18 new tests (`test_agents_every_provider.py` 8, `test_model_prices.py`
  10), plus edits to five existing test files. Against the coder's work in progress, the whole
  suite passed except decision 18 (empty rates were still a 200).
- 02:35:54 "tests final" sent to `t11w`.
- 02:47:35 `t11w` first report: backend 265 passed, `pnpm check` 0 errors, vitest 198. No tester
  test was changed, and none failed at this report. It kept agy's core and simplified around it.
  Outside the named files: two-line renames in `api/help.py` and `api/pipelines.py`
  (`NoOpenRouterKey` became `NotSetUp`).
- 02:48:04 reviewer `t120` (`sol62-xhigh`, footer GPT-6.2-Sol xhigh) got the task, after the
  Codex hooks dialog was closed with Esc.
- 02:51 review round 1: 9 findings. Real bug: 1 (the old key goes to a new address), 2 (an
  address carrying a credential is echoed by GET), 3 (a price in the wrong unit for its slot is
  accepted), 4 (a price edited mid-batch), 5 (clearing an address undone on restart). Real bug or
  spec drift: 6 (Google's no-key wording). Complexity: 7 (the provider guessed from the URL),
  8 (one client built twice), 9 (an unused type). Accepted 1, 2, 3, 5 (fixed another way:
  decision 25), 7, 8, 9. Declined 4 (an exotic case) and 6 (Google stays as today). A fix round
  was needed; sent 02:51:57.
- ≈02:59 `t11w` fix report: 269 passed, `pnpm check` 0 errors, vitest 198. Fixed 1, 2, 3, 5 (as
  decision 25), 7, 8 and 9; one tester test changed by decision 25 (`test_keys` now expects
  `OPENAI_BASE_URL` as the last line); 3 tests added.
- 03:00 manager gate: `uv run pytest -q` 269 passed; `pnpm check` 0 errors and 0 warnings; vitest
  198; `pnpm build` done. Nothing was fixed by hand. `.env` mtime 01:35, so no worker wrote it.
- 03:00 committed on `main` as "M1: …".

### M3: the picker and the AI models tab (main tree)

- 03:05 `muse usage`: "Weekly: 99% used, resets in 54m"; window 0%. The coder waits for Muse's
  reset (decision 28).
- 03:07:21 tester `t124` (opus-xhigh) launched.
- 03:16 tester report, final after two small changes to decision 29. There are 33 vitest in
  `frontend/src/lib/modelPicker.test.ts` and 6 pytest in `backend/tests/test_settings_chosen.py`.
  All of them fail for the right reason (the module, or `chosen`, is missing); the other 286
  pass.
  - One Claude Code prompt ("can't rule out a dangerous removal") came from the tester's own
    scratch check. The manager answered No, and the tester split the command.
- 04:00:04 Muse reset ("Weekly: 0% used, resets in 6d 23h"; window 0%, resets in 2h 49m).
- 04:00:15 coder launched: hc template `wonder-full-max` (Muse CLI, `muse-wonder-full-1.0`, effort
  max, YOLO), terminal `t125`, with the task in the launch. No trust dialog; the task arrived.
  Tests were final before it started. Session id: (to fill).
- ≈04:29 first report: pytest 292, svelte-check 0 errors and 0 warnings, vitest 207, scratch build
  ok. It also rehearsed the seven walk steps headless on 8488. All 39 of the tester's tests passed;
  none was changed. Tests it adjusted to the spec: `settingsTabs.test` (the tab label),
  `providers.test` (dropped the cases for the removed default tables), `test_agents_openrouter`
  (the 422 wording now says AI models) and `test_catalog` (imports the shared fake).
- Outside the brief's list: `backend/tests/test_agents_openrouter.py` (a wording change). It left
  'Advanced settings' strings in other files alone, as out of scope (decision 35 picks them up).
- 04:30:31 reviewer `t128` (`sol62-xhigh`, footer GPT-6.2-Sol xhigh) got the task, after the
  Codex hooks dialog was closed with Esc; the walk runs on 8486 (practice server `t126`, scratch
  build) with headless Chrome on CDP 9555 (`t127`).
- ≈04:38 review round 1: the walk passed all seven steps. The confirmed Sunra rate priced the
  practice run's planning exactly (270 in, 266 out, $0.01843528). There were 10 findings.
  - Real bug: 1 (the closed row can read Free while the ledger uses `PRICES`), 2 (a stale
    "not set up" after saving a key), 3 (a maker filter hidden by search), 4 (focus skips past
    the confirm box), 5 (an empty maker collides with All makers), 6 (the failed list hides its
    recovery, and the footer claims a built-in list).
  - Complexity or wording: 7 (help contradicts the optional key), 8 (a row fabricated to
    format a price), 9 (the effort text is cut off), 10 (the practice failure keys on the host).
  - Accepted 1–9 (1 as decision 36); declined 10 (decision 37). Decision 35's renamed strings
    were added to the round. A fix round was needed; sent 04:39:26.
- Muse at review time: window 15% used, weekly 5% used.
- ≈04:52 fix report: findings 1–9 and decision 35 done, none declined. pytest 293, svelte-check
  0 errors and 0 warnings, vitest 208, plus its own extended walk on 8488.
- ≈04:55 the manager's spot check on 8486 (scratch build, headless Chrome screenshots at 1440 and
  390 px) found one copy nit ("Search 1 models"), fixed by the coder in one line. The manager
  fixed nothing by hand.
- ≈04:58 manager gate: pytest 293 passed; svelte-check 0 errors and 0 warnings; vitest 208 (19
  files); `pnpm build` done. `.env` mtime still 01:35.
- Muse at the end: window 21% used, weekly 7% used. M3 took about 7% of Muse's week, from a
  0% start.
- Committed on `main` as "M3: …".

## Checkpoint 2 — agy coder switch, 2026-11-30

Scope: agy's frozen 02:30:43 patches only; opus takeover and later results excluded.
Assessor: `t11x`, `terra-xhigh`; footer confirmed GPT-6.1 Terra xhigh.

| Measure | M1 — agy `t11t` | M2 — agy `t11r` |
|---|---|---|
| Time to correct / first-report tests | Unmeasured: no report or reviewer pass before quota stop. Tester pass share unmeasured: no first report. Task 02:23:08; stopped ≈02:30. | Unmeasured: no reviewer pass before quota stop. Report ≈02:29; agy reported 244 existing tests passed, but tester tests were not final, so their pass share is unmeasured. Task 02:22:49; stopped ≈02:30. |
| Review turns | Unmeasured: no reviewer verdict recorded before switch; findings and repeats unmeasured. | Unmeasured: no reviewer verdict recorded before switch; findings and repeats unmeasured. |
| Efficiency | Snapshot: 19 files, +455/−131. `providers.test.ts` was permitted; other out-of-scope edits unmeasured because the full assigned file list is not in the log. Rework and reviewer-flagged complexity unmeasured. | Snapshot: 3 tracked files +6 and 2 new files totalling 893 lines; all within scope including decision 4 shared files. Rework and reviewer-flagged complexity unmeasured. |
| Tokens / quota | Input and output unmeasured; quota % unmeasured. Stopped with low-credits message. | Input and output unmeasured; quota % unmeasured. Stopped with individual quota reached. |

Static snapshot observations, not reviewer verdicts or test results:
- M1 `api/settings.py` accepts an empty `rates` dict, and `costs.rates_for` treats it as a price; token pricing defaults missing rates to zero. This can accept an unpriced wording model and understate cost.
- M2 `catalog.py::_or_video_pricing` skips unknown SKU keys and still returns rates if any known key exists; the plan requires confirmation for any other key, so a mixed SKU can bypass confirmation.

Verdict: Both contributions were interrupted before correctness could be established.
Verdict: M2's reported 244 existing passes do not measure the new tester suite; M1 had no first report.
Verdict: Diff size alone does not establish efficiency; the two static pricing risks need verification in the continuing work.

Missing evidence: the manager log and snapshots contain no reviewer pass, first-report tester results, or review findings. `hc get t11t/t11r` returned not found, so turn counts are unmeasured. `agy conversations list` identifies M1 `a52ece56-80eb-4884-9119-8dd3cec1dcd9` and M2 `97319985-aabd-4c99-85a0-6740373c2121`; their local SQLite `gen_metadata` blobs contain numeric protobuf fields, but no field schema was found to identify token totals. `protoc` is unavailable; raw wire inspection did not establish field meanings, and `agy conversations --help` exposes no usage export. Quota percentage was absent from the recorded start/end screens. No tests or network calls were made for this checkpoint.


## Checkpoint 1 — opus-max takeovers after M1 and M2 commits, 2026-11-30

Scope: opus's takeover and fix work on agy's uncommitted M1/M2 snapshots; committed diffs also include agy, testers and manager work. Assessor footer: GPT-6.1 Terra xhigh. Times local (UTC+4).

### M1 — `t11w`, `claude-opus-5-5`, session `f18c4a8a-0b9b-4e18-80b6-0394ca454f0a`

| Measure | Evidence |
|---|---|
| Time to correct / first-report tests | Reviewer pass and first-report-to-pass time unmeasured: no pass recorded. First report 02:47:35; fix report ≈02:59. All 18 new tester tests passed at first report; other edits to existing tests are not a separately counted denominator. |
| Review turns | One recorded round, 9 findings: 5 bugs, 1 bug or spec drift, 3 complexity. Seven accepted and fixed; 2 declined. One fix round; rounds to reviewer pass and repeated findings unmeasured, no subsequent reviewer verdict recorded. |
| Efficiency | Commit `ed0a67e`: 30 files, +1,147/−211 including tests and manager docs; production paths alone 20 files, +449/−166, excluding frontend test. `api/help.py` and `api/pipelines.py` outside named files were small renames. No manager manual fixes. Sizes are shared-work totals, not opus-only output. |
| Token usage | 29,228,657 input total: 238 uncached, 362,698 cache creation, 28,865,721 cache reads; 118,661 output. Quota % unmeasured. |

### M2 — `t11v`, `claude-opus-5-5`, session `edc790cf-bbfd-467d-8494-f5020ad164e7`

| Measure | Evidence |
|---|---|
| Time to correct / first-report tests | Reviewer pass and first-report-to-pass time unmeasured: no pass recorded. First report 02:52:19; fix report ≈03:04. All 16 tester runs passed at first report. |
| Review turns | One recorded round, 8 findings: 3 bugs, 3 test gaps, 2 complexity. Seven accepted and fixed; 1 complexity finding declined. One fix round; rounds to reviewer pass and repeated findings unmeasured, no subsequent reviewer verdict recorded. |
| Efficiency | Commit `5d12580`: 24 files, +1,955/−1 including tests, fixtures and manager docs; backend production paths 9 files, +574. One existing tester test outside named files adjusted for required query parameters. Manager manually resolved 2 shared-line rebase conflicts using M1's side. Sizes are shared-work totals, not opus-only output. |
| Token usage | 15,077,601 input total: 122 uncached, 327,870 cache creation, 14,749,609 cache reads; 165,838 output. Quota % unmeasured. |

Verdict: Both first reports passed their new tester runs; the reviewer found material bugs in both.
Verdict: Both had one recorded review and one fix round; the log does not establish an independent reviewer pass after fixes.
Verdict: The manager's gates passed and both sprints were committed; neither commit size nor usage is a clean comparison of coder efficiency because work and scope differ.

Usage method: selected each coder by its first user task in the named Claude project directories; summed `message.usage` from the last record per message ID, including cached input and output, through the last recorded usage (M1 02:59:24; M2 03:02:45). Cache reads count each request's reused input, not unique text. Sessions exclude tester, reviewer and manager usage. The manager log has no Claude quota start/end percentages or post-fix reviewer verdict; `hc get t11w/t11v` returned not found, so their turn counts are unmeasured. No tests or network calls were made for this checkpoint.


## Checkpoint 3 — final coder assessment, 2026-11-30

Assessor `t11x`: footer GPT-6.1 Terra xhigh. Times local (UTC+4). M3 Muse session `01a229c0-91c7-73d3-a3d7-ab8d811835b4` was identified by workspace, model and 04:00:15 start in the local session index.

### M3 — `t125`, Muse `muse-wonder-full-1.0`, max

| Measure | Evidence |
|---|---|
| Time to correct / first-report tests | Launched 04:00:15; first report ≈04:29, about 29 minutes later. All 39 tester tests passed (33 vitest, 6 pytest); none changed. Reviewer passed all seven walk steps ≈04:38 but also reported 10 findings. Time to reviewer pass unmeasured: no overall post-fix reviewer verdict recorded. |
| Review turns | One recorded review: 6 bugs and 4 complexity or wording findings. Nine accepted and fixed; one declined. One fix round plus a later one-line copy fix after the manager spot check. Rounds to pass and repeated findings unmeasured; no post-fix reviewer verdict recorded. |
| Efficiency | Commit `32571ca`: 30 files, +2,515/−384, including tester and manager docs; production paths 15 files, +1,648/−220. Initially one outside-list test wording edit; decision 35 added further wording changes to the fix round. Manager fixed nothing by hand. Diff is shared work, not Muse-only output. |
| Tokens / quota | Main-root runs: 27,579,724 input tokens including 27,047,040 cached, and 97,258 output. Including three recorded reminder-child calls: 27,972,930 input including 27,276,130 cached, and 100,337 output. Account readings moved from 0% to 21% window and 0% to 7% weekly; these are account-level rounded changes, not exact per-task cost. |

### Comparison at the recorded checkpoints

| Coder | Comparable evidence and limits |
|---|---|
| agy, M1/M2 | Approximately eight minutes each before quota stops; no M1 report, M2 reported 244 existing tests before tester tests were final. Neither had a reviewer pass or measured first-report tester share. Token totals and quota % unmeasured. |
| opus-max, M1/M2 | Took over agy's unfinished work at ≈02:31. First reports 02:47:35 and 02:52:19 passed 18 new tests and 16 tester runs respectively. Each had one review and one fix round; no post-fix reviewer pass is logged. M1 input/output 29,228,657/118,661; M2 15,077,601/165,838, including cached input. |
| Muse, M3 | Started after the other sprints and with its tests already final; first report passed 39/39. One review and fix round followed, plus a copy fix; the logged gate passed. M3 was frontend-heavy with a visual walk, unlike the backend-heavy takeovers. |

Verdict: All three produced code, but agy's quota interruption leaves correctness and review-turn comparisons incomplete.
Verdict: Opus and Muse passed their respective new tests at first report; their reviewers still identified bugs, and the log records no overall post-fix reviewer pass for any sprint.
Verdict: Different tasks, inherited work, test readiness and provider accounting prevent a fair speed, quality or token-efficiency ranking.

Usage method: `muse trace inspect --all-runs` reports three main-root run summaries; summed once per run, cached input is included in input and reasoning in output. Session `goal_usage_attribution` records add three separately identified reminder-child calls; tool attribution is excluded. Claude's earlier totals use its own session usage format, and agy's protobuf totals remain unmeasured. `hc get t125` returned not found, so its turn count is unmeasured. No tests were run during this checkpoint.

## Addendum: agy tokens (planner, 2026-11-30)

The earlier "unmeasured" for agy is now measured. The usage record sits in `gen_metadata.data`,
field 1.4, decoded without a schema:
- `.2` input not from cache
- `.5` cache reads
- `.3` output (= `.9` thinking + `.10` answer text in all 72 rows)
- `.6` provider
- `1.19` model name

Two checks back the field meanings. In every row, `.3` equals `.9` plus `.10`. And `.2` plus
`.5` sits a few thousand tokens under field 1.9.10.1, agy's own context-size figure (limit
1.9.10.4 = 512000), shrinking from about 5.9k to about 0.1k.

| Sprint | Conversation | Model calls | Input incl. cache (not cached + cache reads) | Output (thinking + answer) |
|---|---|---|---|---|
| M1 | `a52ece56` | 34 | 6,122,303 (297,171 + 5,825,132) | 68,764 (39,589 + 29,175) |
| M2 | `97319985` | 38 (last one refused for quota, 0 tokens) | 4,555,913 (205,784 + 4,350,129) | 67,457 (41,602 + 25,855) |

On the same basis as the Claude and Muse figures above, these cover about 8 minutes each and
neither got as far as a review, so they are not comparable per sprint.
