# Coder assessment protocol

Off by default. It runs only for a plan the owner names. docs/15 is the first, enabled
2026-11-30. Owner's words: "an assessment agent that'll assess the 2 coders, their performance
(how quickly they get the code right and in how many review turns), their efficiency, and token
usage … only sparsely … at natural checkpoints."

## Who

- **Assessor:** one Codex `terra-xhigh` terminal (gpt-6.1-terra, xhigh) named `assessor`, started
  by the manager at the first checkpoint and reused after that.
- It is read-only. It writes only to its plan's assessment file, `docs/<nn>-assessment.md`.
- It never opens `.env`, `credentials.json` or `data/`. It runs no tests and makes no paid or
  network calls.
- **No fallback model:** the owner chose terra. If Codex shows a usage limit, or its footer shows a
  model other than gpt-6.1-terra, skip that checkpoint and record it. The final assessment then
  runs when Codex is back.

## When (sparse; development never waits for it)

1. After the first sprint is committed (baseline for the first coder).
2. When the coder changes model (for example, agy's quota runs out). Assess the part the outgoing
   coder did.
3. After the last sprint is committed (final, comparing coders where both did comparable work).

That is at most three runs. The manager sends the checkpoint and goes straight on with the next
sprint. Never run it after a single task or fix round.

## The manager's log (facts only, written as they happen)

The top section of `docs/<nn>-assessment.md`, one block per sprint:
- coder: template, CLI and model, terminal id, session or conversation id
- times (local): task sent; first "done" report; each reviewer verdict; commit
- tests: how many of the tester's tests failed at the coder's first report; gate failures and why
- review rounds: per round, the number of findings, each tagged real bug / complexity / style;
  and whether a fix round was needed
- scope: files touched outside the sprint's Scope; anything the manager had to fix by hand
- usage readings at start and end, where the tool shows them: `muse usage` (window and weekly %),
  agy's footer or quota line, the turn count from `hc get`

## What the assessor measures

| Measure | From |
|---|---|
| Time to correct | first report → reviewer pass (wall clock), and the share of tester tests passing at first report |
| Review turns | rounds until pass; findings per round by type; repeated findings |
| Efficiency | diff size (`git show --stat`) against what the sprint needed; out-of-scope edits; needless complexity the reviewer flagged; rework |
| Token usage | input and output tokens per sprint, from the tool's own local records (below); quota % used |

Where the tokens live (2026-11-30; the assessor checks). One command reads all four on the same
basis: `python3 ~/.agents/skills/herdr-core/scripts/worker_tokens.py <agy|muse|codex|claude> <id>`
(the herdr-core skill, section "Reading a worker's token usage"). The manager notes each
worker's session id in the log before stopping it, because `hc get` forgets stopped terminals.
- **agy:** `~/.gemini/antigravity-cli/conversations/<id>.db` (SQLite), table `gen_metadata`, one
  row per model call. Each `data` blob is protobuf; walk it raw (no `protoc` needed). Field 1.4
  holds usage: `.2` input not from cache, `.5` cache reads, `.3` output (= `.9` thinking + `.10`
  answer text). Field 1.19 holds the model name. `agy conversations list` maps titles to ids.
  Worked example: docs/15-assessment.md, "Addendum: agy tokens".
- **Muse:** `muse trace inspect --help` (session and run logs), `~/.local/share/muse/session-index.db`
  and `muse usage`.
- **Claude** (if a fallback coder ran): the session `.jsonl` under
  `~/.claude/projects/-Users-mali-Development-youtube-shorts-gen-agent/`, field `usage`.

A number not found is written as **unmeasured**, with where it looked. It is never estimated.

## Output

The assessor appends one section per checkpoint, 60 lines or fewer:
- a table per coder per sprint for the four measures
- three lines of verdict
- what data was missing

It reports to the manager with `hc send`. The manager forwards a two-line summary to the planner.
