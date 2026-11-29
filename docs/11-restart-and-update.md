# Feature: Restart button, update check and auto-update

Owner's request (2026-11-29): "would it be possible to build a restart button which restarts
the app fully, also an update listener and auto update which updates the underlying git
repo?", then "yes plan it" and "after planning start development as well". The two open
questions were not answered, so the planner decided them (see Intent): restart **waits**
rather than kills, and a failed update **goes back** to the version before.

Today `start.command` / `start.bat` run `cd backend && uv run python -m app`, which builds the
frontend if it is missing and runs uvicorn in the same process. Stopping it is the only way
to restart, and updating means a manual `git pull` (or a new ZIP, per README).

## Intent

Settings gets a "Shortsmith itself" card: the version you have, what is waiting on GitHub,
"Update and restart", "Restart Shortsmith", and a switch "Update by itself". A banner on every
page says when a new version is ready. The app checks GitHub once an hour.

Goals: one click restarts the app for real (new process, code reloaded). One click updates the
repo and restarts. With the switch on, both happen by themselves at a quiet moment. Neither ever
cuts off a video that is being made or uploaded. A broken update never leaves a dead app.
Non-goals: ZIP copies updating themselves (they have no `.git`; the card says so and points to
the README); a GitHub webhook (a localhost app has no public address, so it polls); choosing a
branch or version; changing the README install steps; scheduled update hours.
Anti-goals: a test, the practice server or a walk running git, `uv` or `pnpm` in the real repo;
`git reset --hard`, `git stash`, `git clean` or anything else that can lose local work; an
update while there are uncommitted changes or local commits; a new dependency; git ever waiting
for a password in the terminal.

Decided by the planner:
- **Busy means wait.** A video in `queued`, `generating`, `reviewing`, `approved` or
  `publishing` (`scheduler._WORKING` plus `publishing`) makes Restart and Update answer 409
  with one plain sentence. Auto-update skips that hour. Killing a stage loses paid clips, and a
  cut upload becomes a "check your channel" failure.
- **Rollback.** If a step of the update fails, or the new version exits with an error within
  60 s of starting, the launcher goes back to the previous commit and starts that. It does not
  try the same version again until a newer one appears.
- **Auto-update is off by default.** This folder is also the dev checkout where `hc` agents
  edit and the manager commits. The dirty-tree and local-commits checks also protect it.

## Approaches (picked: A)

- **A. A small launcher process starts the server as a child process.** The child exits with
  code 3 (restart) or 4 (update). The launcher updates between runs and starts it again. It
  works the same for start.command, start.bat and a manual run, and the update runs while no
  server holds the venv (Windows cannot replace loaded `.pyd` files).
- B. `os.execv` the server in place. Rejected: on Windows it spawns a detached copy and the
  console's `uv run` returns. It also cannot update the venv safely.
- C. A loop in start.command / start.bat. Rejected: two shell dialects, and a manual
  `uv run python -m app` would not get it.

## Backend

**`app/updates.py`** (new, standard library only: the launcher imports it):
- `RESTART = 3`, `UPDATE = 4`; `class UpdateFailed(Exception)` carries a plain sentence.
- `_git(repo, *args) -> str` runs `git -C repo …` with `GIT_TERMINAL_PROMPT=0`,
  `GIT_SSH_COMMAND="ssh -o BatchMode=yes"` and a 60 s timeout, so it never waits for a
  password.
- `check(repo: Path, failed: str = "") -> dict`. If `repo / ".git"` is missing it returns
  `can_update: false` **without running git**. On macOS, `/usr/bin/git` without the developer
  tools opens an install dialog. Otherwise it runs `fetch`, then reads HEAD, `@{u}` and
  `rev-list --count` both ways, plus `status --porcelain --untracked-files=no`. It returns
  `{can_update, version (short HEAD), version_date (HEAD commit date), behind, changes (newest
  ≤5 commit subjects in HEAD..@{u}), problem (str|None), checked_at}`. The first reason that
  applies becomes `problem`. Each is one sentence:
  - the fetch failed: "Couldn't reach GitHub to check for updates. Shortsmith tries again every
    hour."
  - there is no upstream branch
  - there are uncommitted changes to tracked files
  - there are local commits not on GitHub
  - `@{u}` equals `failed`: "The last update didn't start, so Shortsmith went back to the
    version before. It will try again when a newer version comes out."

  `check` never raises.
- `apply(repo) -> None`. It runs `merge --ff-only @{u}`, with no network; the caller just
  checked. Then `uv sync` in `backend/` (always: fast when nothing changed), and
  `build_frontend(repo)` only if `diff --name-only old HEAD` touches `frontend/`. Any failure
  raises `UpdateFailed`. It does not use `git pull`: `pull.rebase` config could rebase.
- `rollback(repo, old) -> None`. It runs `git reset --keep old`, which refuses rather than lose
  local changes, then `uv sync` and `build_frontend(repo)`.
- `build_frontend(repo)`: `pnpm install --frozen-lockfile` then `pnpm build` in `frontend/`
  (full path from `shutil.which`, as today). A non-zero exit raises `UpdateFailed`.
- `head(repo)`, `upstream(repo)`: shas, for the launcher.

**`app/__main__.py`** (rewritten, standard library + `app.updates` only):
- `main()`: build the frontend if `frontend/build/index.html` is missing. Keep today's messages
  and keep going on failure. Then `sys.exit(run([sys.executable, "-m", "app.serve"], REPO_ROOT))`.
- `run(child, repo) -> int` is the loop. The first run gets `--open-browser`; later runs do not.
  `UPDATE_FAILED=<sha>` goes in the child's environment once an update has failed.
  - Exit 3 → start again.
  - Exit 4 → remember `old = head()`, `apply()`, start again. On `UpdateFailed`, print the
    sentence, `failed = upstream()`, `rollback(old)`, then start again.
  - The child exits with anything but 0/3/4 within 60 s of starting after an update → print
    "The new version did not start; going back to the one before.", then
    `failed = upstream()`, `rollback(old)`, start again.
  - Anything else → return that code.
  - `# ponytail:` a 60 s window is the crash test. A version that starts but misbehaves later
    is not rolled back.
- Ctrl+C / closing the window stops both, as today. Use `Popen` and, on `KeyboardInterrupt`,
  wait for the child to finish its own graceful shutdown (not `subprocess.run`, which kills it
  after 0.25 s).
- Launcher changes in an update take effect on the next full start (`# ponytail:` note).

**`app/serve.py`** (new; today's server half of `__main__.py`):
`uvicorn.Server(uvicorn.Config(create_app(Config()), host="127.0.0.1", port=...))`. Port 8484,
or `$SHORTSMITH_PORT` (for the manager's scratch run only). It sets `app.state.server = server`,
opens the browser after 1 s only with `--open-browser`, runs, then
`sys.exit(app.state.exit_code or 0)`.

**`app/config.py`**: new fields `repo_dir: Path = REPO_ROOT` (the git copy to check and update)
and `update_failed: str = ""` (filled from the `UPDATE_FAILED` env var by pydantic-settings).

**`app/models.py` / `app/db.py`**: `Settings.auto_update: bool = False`, plus
`_NEW_COLUMNS["settings"]["auto_update"] = "BOOLEAN NOT NULL DEFAULT 0"`. `api/settings.py`:
`SettingsUpdate.auto_update: bool | None`.

**`app/scheduler.py`**: `busy(session) -> int` counts videos in `_WORKING` or `publishing`.

**`app/api/__init__.py`**: `this_computer(request)` raises 403 "This can only be done from
Shortsmith on this computer." in two cases:
- `request.url.hostname` is not `127.0.0.1` or `localhost`: DNS rebinding.
- An `Origin` header is present and its hostname is neither of those. `null` counts as foreign.
  A cross-site POST with no body needs no preflight, so the browser alone does not stop it.

`api/keys.py` PUT uses it instead of its inline check (three users now).

**`app/api/system.py`** (new; registered under `/api`):
- `request_exit(app, code)` sets `app.state.exit_code = code` and, if `app.state.server` exists,
  `server.should_exit = True`. uvicorn then finishes the response and shuts down gracefully.
  Tests and the practice server have no `server`, so nothing stops.
- `GET /updates` returns the last `check()` result (all fields null/0 before the first one),
  plus `started_at` (set in `create_app`; the page uses it to see that a restart happened).
- `POST /updates/check` (`this_computer`) runs `check` in a thread, stores it on
  `app.state.update` and returns it.
- `POST /updates/apply` (`this_computer`): `busy` → 409 "A video is being made or uploaded
  right now. Try again when it's finished.". Then a fresh `check`: a `problem` → 409 with it,
  `behind == 0` → 409 "Shortsmith is already up to date.". Else `request_exit(UPDATE)` →
  `{"restarting": true}`.
- `POST /restart` (`this_computer`): `busy` → 409 (same sentence). Else
  `request_exit(RESTART)` → `{"restarting": true}`.
- `async watch(app)`: first check 10 s after start, then every hour, each through
  `step(app)`. `step(app)` (testable) runs `check` in a thread and stores it. If
  `settings.auto_update`, `behind > 0`, no `problem` and `busy == 0`, it logs one line and calls
  `request_exit(UPDATE)`. `main.py` lifespan starts `watch` beside the worker, only when
  `config.run_worker`, and cancels it on shutdown.

## Frontend

- `lib/types.ts`: `UpdateInfo`. Calls go through `api.get` / `api.post` directly (K1 decision 7).
- `routes/+layout.svelte`: under the practice banner, when `behind > 0 && !problem`, show "A new
  version of Shortsmith is ready." with a link "See what's new" →
  `/settings?highlight=app-updates`. Fetch `GET /updates` on mount and every 15 min.
- New `lib/components/AppUpdates.svelte`: `<section class="card" id="app-updates">` on
  Settings, after the API keys card, with its own buttons and no nested form.
  - Copy example: "You have version 9d376f0 from 29 Nov 2026. Last checked 10:42."
  - "Check now" button.
  - When behind: "3 changes are waiting:" with the subject list, then a primary
    "Update and restart".
  - The `problem` sentence, if any.
  - A switch "Update by itself when nothing is being made", saved through `PUT /settings`
    `{auto_update}`.
  - A secondary "Restart Shortsmith" with one line: "Starts the app again, as if you had closed
    and reopened it."
  - `can_update: false`: "This copy was downloaded as a ZIP, so it can't update itself. The
    README explains how to update it." Restart still shows.
  - After Restart / Update: a 409 shows its sentence. Success shows "Restarting Shortsmith… this
    page reloads by itself." The page polls `GET /updates` every second until `started_at`
    changes, then `location.reload()`. After 3 min: "Shortsmith didn't come back. Look at the
    Terminal window, or start it again."
- `help_articles.json`: new `app-updates` article, `pages ["/settings", "/"]`,
  `show_me {href: "/settings", highlight: "app-updates"}`. It covers:
  - Shortsmith checks GitHub every hour.
  - Updating restarts it in a few seconds, and never while a video is being made.
  - It goes back by itself if a new version doesn't start.
  - ZIP copies don't update.
  - What Restart is for.

## Docs

- `docs/02-architecture.md`:
  - Layout: `serve.py`, `updates.py`, `api/system.py`.
  - HTTP API: `GET /updates`, `POST /updates/check | /updates/apply`, `POST /restart`.
  - Data model: `Settings.auto_update`.
  - Rewrite "Start-up" as launcher → child, with exit codes 3/4 and rollback.
- `README.md`, developer section: `python -m app` is the launcher, `python -m app.serve` the
  server alone. A git copy updates itself from Settings.

## Tests (few, behavioural, no network; never the real repo)

Safety first. `make_config` sets `repo_dir = data_dir / "repo"`, a folder with no `.git`. The
practice server sets `repo_dir` to a temp folder. The conftest audit guard also refuses a
`subprocess.Popen` event that runs `git`, `uv` or `pnpm` with a cwd inside `REPO_ROOT`, or
`git -C` at it. The tester proves the guard with one test.

Real git, local only: a fixture makes a bare `origin.git`, a clone `copy`, and a second clone
that pushes one commit.

- `check`:
  - the new commit gives `behind == 1`, its subject in `changes`, and `problem` None
  - a modified tracked file gives the uncommitted-changes problem; an untracked file does not
  - a local commit not on GitHub gives its own problem
  - a branch with no upstream gives its own problem
  - a removed `origin.git` gives the fetch problem with no exception
  - `failed == upstream sha` gives the went-back problem
  - a folder with no `.git` gives `can_update: false` and runs no git (assert through the
    audit hook or a patched `_git`)
- `apply` fast-forwards `copy` to the new commit. `uv sync` runs every time, `build_frontend`
  only when the commit touched `frontend/` (both patched). `rollback` returns HEAD to `old`
  and leaves an untracked file in place.
- Launcher `run`, with a fake child (`sys.executable -c …` reading its exit codes from a file;
  `apply` / `rollback` patched):
  - [3, 0] → two runs, returns 0, `--open-browser` only on the first
  - [4, 0] → `apply` once, two runs
  - [4, 1 at once] → `apply`, then `rollback(old)`, and the third run sees `UPDATE_FAILED`
  - `apply` raising `UpdateFailed` → `rollback` and run again
  - [1] → returns 1 with no second run
- API, through `TestClient(app, base_url="http://127.0.0.1")`:
  - `POST /restart` → `exit_code == 3`
  - a `generating` video → 409, `exit_code` unset
  - `POST /updates/apply` with `check` patched to behind → `exit_code == 4`; up to date or
    with a problem → 409
  - `Origin: http://evil.example` → 403; base URL `http://evil.example` → 403; also for
    `PUT /settings/keys`
  - `request_exit` with a fake `app.state.server` sets `should_exit`
  - `GET /updates` has the fields and `started_at`
- `step(app)` with `check` patched: auto on, behind, idle → `exit_code == 4`; auto off → none;
  busy → none; problem → none.
- `auto_update` defaults False, round-trips through `PUT /settings`, and an old database gains
  the column. If an old-DB test builds the settings table from today's models, extend its drop
  list (memory: new recipe column).

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md. One sprint, **U1**, backend and frontend.
- **Workers.** Muse is on its weekly limit until 30 Nov, and the owner's last instruction was
  "bypass muse for gpt sol 6.2 xhigh". So the coder is Codex `sol62-xhigh`, the tester
  `opus-xhigh`, and the reviewer a separate fresh `sol62-xhigh`. Codex showed "25% left, resets
  2 Dec" earlier today: if a Codex screen shows a usage limit, switch that role to `opus-max`
  and record it under Manager decisions.
- **Contract first:** check the interfaces above against the code and write differences under
  "Manager decisions" before the tester starts. Commit this plan first: `Plan: restart and
  update`.
- **Scope:**
  - backend: `app/{updates,serve}.py` (new), `app/__main__.py`,
    `app/{config,models,db,scheduler,main}.py`, `app/api/{__init__,system,keys,settings}.py`,
    `app/help_articles.json`, `tests/conftest.py`, `tests/practice_server.py`, the tests
  - frontend: `frontend/src/lib/types.ts`, `routes/+layout.svelte`,
    `routes/settings/+page.svelte`, `lib/components/AppUpdates.svelte` (new)
  - docs: `docs/02-architecture.md`, `README.md`
- **Gates:** `cd backend && uv run pytest -q`; `cd frontend && pnpm check && pnpm build` (the
  build swaps the owner's live page; memory: build gate).
- **Practice server:** it makes a throwaway git pair in its temp folder (bare origin, clone with
  `repo_dir` pointing at it, one waiting commit "Practice change: nicer captions"). It never
  restarts or updates for real: there is no `app.state.server`.
- **Reviewer walk on `PRACTICE_PORT=8486`,** run by the manager as an hc terminal. First confirm
  `repo_dir` is in the temp folder. The walk:
  1. The banner shows on Home, and "See what's new" scrolls to and pulses the card.
  2. The card shows the version, "1 change is waiting" and the subject.
  3. Turn the switch on, reload: it is still on.
  4. Seed a `generating` video, press Restart: the busy sentence shows. Clear it, press
     Restart: "Restarting…", then the page reloads by itself. On the practice server
     `started_at` does not change, so the walk checks the message and the 3-min path through
     the code, not a real restart.
  5. "What is this?" help opens the article.
- **Manager's real launcher check,** after the review and fix round. This is the only real
  restart/update; it runs in the scratch dir, never in the repo:
  1. `git clone --bare <repo> $S/origin.git; git clone $S/origin.git $S/copy`
  2. In `$S/copy/backend`, run `SHORTSMITH_PORT=8488 BROWSER=true uv run python -m app` as an
     hc terminal. The fresh DB starts in practice mode with no `.env` in the copy, so no paid
     call is possible.
  3. Check each of these:
     - `POST /api/restart` → the screen shows a second start.
     - Push a harmless commit to `origin.git`, then `POST /api/updates/check` → `behind 1`,
       then `POST /api/updates/apply` → the screen shows the merge, `uv sync` and a restart,
       and `git -C $S/copy log -1` is the new commit.
     - Push a commit that makes `app/serve.py` raise at import, then apply → "going back"
       appears, HEAD returns to the previous commit, and `GET /api/updates` shows the
       went-back problem.

  Kill the terminal and delete `$S` after.
- One fix round. The commit is local only, `U1: restart button and updates`; nothing pushed.

No paid calls. When finished, add a 10-line "Done" note here and report to `t5d`. Include that
the owner must restart the app once by hand to get the launcher, and that from then on the
Restart button works.

## Left to the builder

Exact copy, the banner's styling, and whether "Check now" shows a spinner.

## Manager decisions

Checked against the code on 2026-11-29 (manager t91) before any test was written.

1. **Workers.** Tester `opus-xhigh`, coder Codex `sol62-xhigh`, reviewer a separate fresh
   `sol62-xhigh`. A role whose Codex screen shows a usage limit moves to `opus-max` (noted here).
2. **Patch points.** `__main__.py` does `from app import updates` and calls `updates.apply`,
   `updates.rollback`, `updates.head`, `updates.upstream` and `updates.build_frontend` through the
   module; `api/system.py` calls `updates.check` the same way. Inside `updates.py`, `apply` and
   `rollback` call two module functions: `uv_sync(repo)` (`uv sync --frozen` in `backend/`) and
   `build_frontend(repo)`. Tests patch these with `monkeypatch.setattr(updates, …)`.
3. **The launcher loads no third-party package.** `__main__.py` and `updates.py` import only the
   standard library (plus `app.updates`). `__main__` works out its own `REPO_ROOT` the way
   `config.py` does instead of importing `app.config`: that loads pydantic, and on Windows
   `uv sync` cannot replace a `.pyd` a running process has loaded.
4. **`uv sync --frozen`, never plain `uv sync`.** A plain sync may rewrite `uv.lock` (another uv
   version), which dirties the tree and blocks every later update. uv is
   `os.environ.get("UV") or shutil.which("uv")` (`uv run` sets `UV`; checked with uv 0.10.0); pnpm
   through `shutil.which` as today. A missing tool raises `UpdateFailed`.
5. **`_git`** also passes `stdin=DEVNULL` and captures output. A non-zero exit, the timeout or a
   missing `git` raises `UpdateFailed` naming the step; `check` catches it and never raises.
6. **`check` result, exact.**
   - Always the keys `can_update, version, version_date, behind, changes, problem, checked_at`.
     `version` = `rev-parse --short HEAD`, `version_date` = `log -1 --format=%cI`, `checked_at` =
     `datetime.now(UTC).isoformat()`, `changes` newest first (at most 5), `behind` = commits in
     `HEAD..@{u}` (0 when unknown).
   - No `.git` (`(repo / ".git").exists()`; in a worktree it is a file): `can_update` False,
     `version` and `version_date` None, `behind` 0, `changes` [], `problem` the ZIP sentence below,
     so `POST /updates/apply` answers 409 with it rather than "already up to date".
   - With `.git`, `can_update` is True even when there is a problem; the other fields are filled
     as far as git can tell.
   - The sentences (tests match the fragment in brackets):
     - fetch: "Couldn't reach GitHub to check for updates. Shortsmith tries again every hour."
       [Couldn't reach GitHub]
     - no upstream: "This copy doesn't follow a branch on GitHub, so it can't update itself."
       [doesn't follow a branch]
     - uncommitted: "Some of Shortsmith's files were changed on this computer, so it won't update
       over them." [changed on this computer]
     - local commits: "This copy has changes that aren't on GitHub yet, so it won't update over
       them." [aren't on GitHub]
     - went back: the brief's sentence [went back]
     - ZIP: "This copy was downloaded as a ZIP, so it can't update itself. The README explains how
       to update it." [downloaded as a ZIP]
7. **`apply`** reads HEAD itself before merging, for the `frontend/` diff. `rollback` always runs
   `uv_sync` and `build_frontend`, as the brief says.
8. **Launcher `run(child, repo) -> int`.**
   - The child inherits the launcher's folder (`backend/`; the project is not an installed
     package, so `-m app.serve` needs it) and `os.environ`, plus `UPDATE_FAILED=<sha>` once an
     update has failed (absent before).
   - Only the first run after a successful `apply` counts as "after an update". After a rollback
     the next run is plain: if it fails too, `run` returns its code. No second rollback, no loop.
   - `rollback` raising `UpdateFailed`: print it and start again anyway.
   - Ctrl+C: catch `KeyboardInterrupt`, wait for the child (it got the same signal and shuts
     down by itself), return its code, no traceback.
   - `# ponytail:` `failed` lives in the launcher's memory, so a full restart forgets it; with
     auto-update on, a broken version is tried once more per full start and rolled back again.
9. **`serve.py`** wraps `server.run()` in `try/except KeyboardInterrupt: pass` as `uvicorn.run`
   does (uvicorn 0.54 re-raises the caught Ctrl+C after its graceful shutdown). The opened URL
   uses the same port.
10. **App state, set in `create_app`:** `exit_code = None`; `update` = the empty result
    `{can_update: None, version: None, version_date: None, behind: 0, changes: [], problem: None,
    checked_at: None}`; `started_at` = `datetime.now(UTC).isoformat()`. In tests "`exit_code`
    unset" means `app.state.exit_code is None`. `GET /updates` and `POST /updates/check` return the
    same shape: the stored result plus `started_at`.
11. **`step(app)` and `watch(app)` are `async`** (`step` awaits `asyncio.to_thread(updates.check,
    …)`); tests run `asyncio.run(step(app))` on a `create_app(config)` app. `step` reads
    `auto_update` with its own `Session(app.state.engine)`. `step` and both routes pass
    `config.update_failed` as `failed`.
12. **`this_computer(request)`** is a plain function, used as a dependency (or called first) on the
    three POSTs and `PUT /settings/keys`. The Origin's hostname comes from
    `urllib.parse.urlsplit`; `null` or unreadable counts as foreign. The new sentence still holds
    "this computer", so K1's `test_keys_can_only_be_changed_from_this_computer` passes unchanged.
    Not on GETs or `PUT /settings`: a cross-site PUT needs a CORS preflight the app never grants.
13. **Audit guard (tester).** The `subprocess.Popen` event's args are `(executable, args, cwd,
    env)`. The program is `Path(args[0]).stem` (`pnpm.cmd` is pnpm; a string `args` means its first
    word). The folder it acts on: for git the `-C` path when given, else `cwd`; for uv and pnpm
    `cwd`. `cwd=None` means `os.getcwd()`, which is `backend/` under pytest, so it is refused.
    The existing ffmpeg/ffprobe calls are not affected.
14. **Git in tests and the practice server never reads the owner's git config.** The fixture sets
    `GIT_CONFIG_GLOBAL` to an empty temp file, `GIT_CONFIG_NOSYSTEM=1` and the `GIT_AUTHOR_*` /
    `GIT_COMMITTER_*` names with `monkeypatch.setenv`, so `_git` runs isolated too. The practice
    server gives its own commits `-c user.name=… -c user.email=… -c commit.gpgsign=false`.
15. **Old database.** The settings old-DB test in `test_providers_app.py` creates its row from
    today's models and drops only the provider columns, so `auto_update` needs no entry there. The
    new test drops `auto_update` itself and checks that `init_db` brings it back as False.
    `test_api.py`'s `DEFAULT_SETTINGS` may gain `auto_update: False`.
16. **Frontend.**
    - `types.ts`: `UpdateInfo` (decision 10's shape, `started_at: string`) and
      `Settings.auto_update: boolean`.
    - The banner hides silently when `GET /updates` fails. The build swaps the owner's page at
      once, and their running server has no such route until they restart it by hand once.
    - `AppUpdates.svelte`'s `<section class="card" id="app-updates">` renders at once, outside any
      `{#if}`, so `?highlight=app-updates` finds it (K1 decision 10). It loads `auto_update` with
      its own `GET /settings` and saves `PUT /settings {auto_update}`. The main form's save list
      stays as it is: it never sends `auto_update`, so neither save undoes the other.
    - While waiting for a restart, failed polls are expected (the server is down) and ignored;
      only a new `started_at` or the 3 minutes end the wait.
    - "What is this?" on the switch is `Field`'s inline help (K1 decision 8); the `app-updates`
      article is in the Help drawer on `/settings` and `/`, and its "Show me" goes to the card.
17. **Nobody runs the launcher or the server from this repo.** `python -m app` or
    `python -m app.serve` here would fetch the real repo every hour. Coders check their work on the
    practice server with `PRACTICE_PORT=8487`. The one real launcher run is the manager's, in a
    scratch clone.
18. **Walk seed.** For step 4 the manager puts a video in the practice server's temp `app.db` with
    `sqlite3` in `publishing` (`busy` counts it and the worker never advances it, so it stays put),
    then sets it to `failed` to clear it.
19. **Skipped:** a lock between the busy check and the shutdown (the worker could start a stage in
    that sub-second window); keeping `failed` across a full restart (decision 8).
20. **uvicorn's own exit 3.** uvicorn 0.54's `Server.startup` calls `sys.exit(3)` (its
    `STARTUP_FAILURE`) when the port is taken or the lifespan fails. That is the same number as
    `RESTART`, so the launcher would restart forever, and an update that fails at start-up would
    never roll back. `serve.py` turns any `SystemExit` from `server.run()` into exit 1 (found by
    the manager while checking the coder's work; one real test with a taken port).
21. **Review (nine findings; Chrome walk passed at 1280 and 375 px).** Accepted:
    - `rollback(repo, old, installed)` resets only while HEAD is still the installed commit;
      otherwise it refuses with a sentence before running git, uv or pnpm. `reset --keep`
      protects edits, not a commit made during the update.
    - `_run` has a 10-minute timeout, so a stuck uv or pnpm goes down the rollback path.
    - When `apply` fails with HEAD still at `old` (refused before the merge), the launcher just
      starts the same version again: no rollback, no tools, no `UPDATE_FAILED`.
    - `_git` also sets `GCM_INTERACTIVE=never`, so Git Credential Manager fails instead of
      opening a sign-in window every hour.

    Declined:
    - Marking server-only runs. The README says `python -m app.serve` has no launcher to bring
      it back.
    - Keeping the old build aside. Rollback rebuilds the pages, and the next start rebuilds a
      missing build, so this covers only a double failure.
    - `REPO_DIR` overriding `repo_dir`. Nothing sets it.
    - A second click changing a restart into an update. That takes two clicks in the same
      second, and an update includes the restart.
    - Sharing one store between the banner and the card. The gap is cosmetic: the card has
      "Check now" and the banner refreshes every 15 minutes.
22. **Workers as planned.** Codex screens said "weekly limit: 25% left" (24% at review); no
    limit was hit, so no role moved to `opus-max`. For step 4 the reviewer ran the manager's
    `sqlite3` line to clear the seeded video.

## Done (2026-11-29, U1)

- `python -m app` is now a standard-library launcher (`__main__.py`) that runs
  `python -m app.serve` as a child. Exit 3 restarts it. Exit 4 updates it: ff-only merge with no autostash,
  `uv sync --frozen`, and a page build if `frontend/` changed. A failed step or a crash within 60 s
  goes back with `git reset --keep`, but only while HEAD is still the installed commit.
- `updates.check` fetches and reports what is behind, the newest 5 subjects and one plain problem
  sentence; it never raises, and ZIP copies run no git. An hourly watcher checks first after 10 s.
  Auto-update is off by default and skips while a video is busy.
- New routes: `GET /api/updates`, `POST /api/updates/check`, `POST /api/updates/apply`, `POST
  /api/restart`. A busy video gives 409. The POSTs and `PUT /settings/keys` refuse a foreign host
  or Origin (403).
- Settings card "Shortsmith itself", a banner on every page and an `app-updates` help article.
  `docs/02-architecture.md` and the README are updated.
- uvicorn's own exit 3 (port taken, start-up failure) becomes exit 1, so it can never read as
  "restart" (decision 20).
- Gates: 211 backend tests (41 new in `test_updates.py`, `test_system_api.py` and the guard), `pnpm
  check` 0/0, build ok, vitest 74. The audit guard refuses git, uv and pnpm in the real repo.
  `.env` unchanged (checked by stat).
- Reviewer's Chrome walk on 8486 passed at 1280 and 375 px. Nine findings: four fixed, five
  declined (decision 21).
- Manager's real launcher check in a scratch clone (port 8488, no `.env`, fresh practice DB). It
  restarted, updated to a pushed commit, and rolled a broken `serve.py` back to the previous
  commit, with the went-back problem shown. A second launcher on the taken port exited 1 once, and
  Ctrl+C stopped both cleanly. The scratch folder is deleted.
- Left as is: the merge prints nothing (git output is captured; HEAD shows it ran); `failed` is
  forgotten on a full restart (decision 8).
- The owner must restart Shortsmith once by hand (close it, start it again) to get the launcher.
  Until then the new card's "Check now" shows an error, because the running server has no such
  route. After that, Restart and Update work from Settings.
