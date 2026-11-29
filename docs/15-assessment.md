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
