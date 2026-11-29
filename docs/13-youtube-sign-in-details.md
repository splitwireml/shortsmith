# Feature: YouTube sign-in details in the app

Owner's report (2026-11-29): on a second computer, Connect YouTube said "YouTube could not be
connected just now. Try again in a moment." Cause: that computer has no `credentials.json`
(git ignores it), and nothing in the app asks for the Google client ID and secret; only the
README does. The server's 400 sentence ("…credentials.json is missing…") was thrown away by
`YoutubeConnect.svelte`, which shows a fixed "try again" line, so retrying could never help.
Owner: "this can't be, issue a fix plan, fix it, then push again such that it's doable in app".

## Intent

The YouTube card (Settings and the setup guide, both `YoutubeConnect.svelte`) asks for the
Google client ID and client secret when they are missing, saves them to `.env` like the API
keys, and then offers Connect. No file to copy, no README trip.

Goals: a fresh computer can go from nothing to a connected channel inside the app. A refused
Connect shows the server's own sentence.
Non-goals: a file upload for `credentials.json`; checking the ID/secret with a live Google call
(the sign-in itself tells); removing the details (paste new ones).
Anti-goals: the secret in any response, log line, error message, test, fixture or doc; a test
or the practice server touching the owner's real `.env` or `credentials.json`; a new dependency.
**Keep legacy:** an existing `credentials.json` keeps working untouched (memory: keep legacy).

## Approaches (picked: A)

- **A. Two new `.env` values, saved through the existing `PUT /settings/keys`.** Reuses
  `save_keys` (atomic, 0600, loopback-only guard). `connect` builds the client config from them
  with `InstalledAppFlow.from_client_config`; with none set it falls back to `credentials.json`.
- B. Upload `credentials.json` from the browser. Rejected: multipart upload, a second secret
  store, and the conftest guard already forbids that path.
- C. Rows in the API keys card. Rejected: the person is looking at the YouTube card when they
  need it, and the setup guide has no API keys card.

## Backend

**`app/config.py`**
- `google_client_id: str = ""` (env `GOOGLE_CLIENT_ID`; not a secret, but never echoed),
  `google_client_secret: SecretStr = SecretStr("")` (env `GOOGLE_CLIENT_SECRET`).
- `credentials_path: Path = REPO_ROOT / "credentials.json"`, so tests and the practice server
  point it into their temp folder (same idea as `env_path`).
- `save_keys` wraps `google_client_secret` in `SecretStr` (today only `*_api_key` is).

**`app/youtube.py`**
- `can_connect(config) -> bool`: both `.env` values set, or `config.credentials_path` is a file.
- `connect`: if both `.env` values are set, `InstalledAppFlow.from_client_config({"installed":
  {client_id, client_secret, auth_uri, token_uri}}, SCOPES)`; else the old
  `from_client_secrets_file(config.credentials_path)`; else `RuntimeError` with
  "Add your Google client ID and secret first, under Your YouTube channel in Settings."
  The `.env` pair wins when both exist. Check the dict shape against the **installed**
  `google_auth_oauthlib` source (`.venv`), not memory, and add one line to `docs/research.md` §5.
- `REPO_ROOT / "credentials.json"` is no longer used directly anywhere.

**`app/api/youtube.py`**: `GET /youtube/status` (and the connect/disconnect answers) add
`can_connect: bool`, computed in the route so `youtube.status()` and its cache stay as they are.

**`app/api/keys.py`**: `KeyChanges` gets `google_client_id` and `google_client_secret`. Checks
(same "nothing written unless every field is valid" and "never repeat the value" rules):
- ID: stripped, `[A-Za-z0-9._-]{1,200}\.apps\.googleusercontent\.com`, else 422 "That doesn't
  look like a Google client ID. It ends in .apps.googleusercontent.com."
- Secret: the existing key pattern, else 422 "That doesn't look like a Google client secret.
  Paste only the secret itself."
- `KeyStatus` is unchanged (the YouTube card reads `can_connect`).

**`app/api/status.py`**: when not connected and `can_connect` is false, the YouTube check says
"YouTube needs your Google client ID and secret before it can connect. Add them under Your
YouTube channel in Settings."

## Frontend

- `YoutubeConnect.svelte`:
  - **Bug fix:** connect and disconnect `catch` show `caught.message` when it is an `Error`
    (the server's sentence), falling back to today's line otherwise.
  - When `can_connect` is false: instead of the Connect button, a short form with "Google client
    ID" (text) and "Google client secret" (`type="password"`, `autocomplete="off"`), one Save
    button (`api.put('/settings/keys', {google_client_id, google_client_secret})`), then reload
    status. Short how-to beside it: the README's five Google Cloud steps condensed, with a link
    to `https://console.cloud.google.com/apis/credentials`. Errors show the server's sentence.
  - When `can_connect` is true: a small "Change Google sign-in details" button reopens the same
    form (a wrong secret only shows up when Google refuses the sign-in). Boxes start empty.
  - If the file grows past ~200 lines, move the form into `GoogleClientForm.svelte`.
- `lib/types.ts`: `YoutubeStatus.can_connect: boolean`.
- `help_articles.json`: new `youtube-google-app` ("Getting a Google client ID and secret", the
  README steps, `show_me` → `/settings`, highlight `youtube-connect`); update `connect-youtube`
  so it mentions the details step.

## Docs

`README.md` "Publishing to YouTube": step 5 becomes "copy the client ID and secret into
Shortsmith (Settings → Your YouTube channel)"; a `credentials.json` in the folder still works.
The ZIP-update list keeps `credentials.json` as "if you have it". "Your data and keys": the
client ID and secret live in `.env`. `docs/02-architecture.md`: `can_connect`, the new key
fields, `credentials_path`.

## Tests (few, behavioural, no network; never the real `.env` / `credentials.json`)

`make_config` sets `credentials_path = data_dir / "credentials.json"`; assert it is under
`data_dir`. The practice server sets it inside its temp folder.

- PUT keys with both Google fields: the temp `.env` gets `GOOGLE_CLIENT_ID=` and
  `GOOGLE_CLIENT_SECRET=` (other lines kept), `config` is updated, and no response (keys, youtube
  status, settings, status) contains either value — extend the existing no-secret test.
- A bad ID and a bad secret each give 422, a body without the value, and an unchanged `.env`.
- `GET /youtube/status` `can_connect`: false with nothing; true with the `.env` pair; true with
  only a file at `credentials_path`.
- `POST /youtube/connect` with nothing: 400 naming Settings, no thread started.
- `connect` with the pair calls `from_client_config` with an `installed` dict holding them (flow
  patched, nothing opened); with only the file it calls `from_client_secrets_file(credentials_path)`;
  with both, the pair wins.
- The status check sentence when `can_connect` is false.

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md. One sprint, **Y1**, backend and frontend.
- **Workers.** Tester `opus-xhigh`. Coder: Muse is on its weekly limit until 30 Nov ~04:00,
  so Codex `sol62-xhigh` (owner's last instruction); Codex showed ~12% weekly left after R5, so
  if a Codex screen shows a usage limit, the coder is `opus-max`. Reviewer: a separate fresh
  `sol62-xhigh`; if Codex is limited, a fresh `opus-xhigh` (record it under Manager decisions).
  The coder may start reading beside the tester and writes tested code after "tests final".
- **Contract first:** check the interfaces above against the code, write differences under
  "Manager decisions", then commit this plan: `Plan: YouTube sign-in details in the app`.
- **Scope:** backend `app/{config,youtube}.py`, `app/api/{youtube,keys,status}.py`,
  `app/help_articles.json`, `tests/conftest.py`, `tests/practice_server.py`, the tests;
  frontend `lib/types.ts`, `lib/components/YoutubeConnect.svelte` (+ `GoogleClientForm.svelte`
  if split); docs `README.md`, `docs/02-architecture.md`, `docs/research.md` (one line).
- **Gates:** `cd backend && uv run pytest -q`; `cd frontend && pnpm check && pnpm build` (the
  build swaps the owner's live page; memory: build gate).
- **Reviewer walk on `PRACTICE_PORT=8486`,** run by the manager as an hc terminal; first confirm
  its `env_path` and `credentials_path` are in the temp folder. The walk:
  1. Settings → Your YouTube channel shows the two boxes and no Connect button; Home's YouTube
     check says the details are needed.
  2. A bad ID shows the plain sentence; nothing is saved.
  3. Paste `123456789-abc.apps.googleusercontent.com` and `GOCSPX-practice12345`, Save: the
     Connect button appears; reload, still there. Press Connect (stubbed): connected.
  4. "Change Google sign-in details" opens empty boxes.
  5. The setup guide's YouTube step shows the same flow.
  6. Neither pasted value appears on any page or in any network response.
- Commit locally (`Y1: YouTube sign-in details in the app`), **do not push**, add a 10-line
  "Done" note here, and report to `t5d` (the planner pushes). Say "restart the app" (new
  Config fields).

## Left to the builder

Exact copy, how the how-to is laid out (list or `<details>`), and the form's placement in the card.

## Manager decisions

Checked against the code on 2026-11-29 (manager t10h) before any test was written.

1. **Workers.** Tester `opus-xhigh`. Coder Codex `sol62-xhigh` (Muse limited until 30 Nov),
   `opus-max` if a Codex screen shows a usage limit. Reviewer a separate fresh `sol62-xhigh`
   (fresh `opus-xhigh` if Codex is limited).
2. **Who edits what.** Tester: `tests/conftest.py` and test files only. Coder: everything else
   in Scope, `tests/practice_server.py` included. The coder writes `app/` Python only after
   "tests final"; before that, the frontend, help articles, docs and practice server. No
   `pnpm build` in `frontend/` and no `pnpm dev` (they hit the owner's live app on 8484): self-check
   with a scratch build served by the practice server on 8487.
3. **`make_config` and the practice server** also pass `google_client_id=""` and
   `google_client_secret=""` (like the provider keys, so a developer's shell variables never reach
   a test), and `credentials_path=data_dir / "credentials.json"`.
4. **Existing exact-shape test (tester's to update):**
   `test_youtube.py::test_an_expired_google_sign_in_means_needs_reconnect` compares
   `/youtube/status` with `==`; its dicts gain `"can_connect": False`. `test_real_run.py` patches
   `youtube.status` itself and is unaffected (the route adds `can_connect`).
5. **"Both set"** means `config.google_client_id` and `config.google_client_secret.get_secret_value()`
   are both non-empty. One alone counts as not set (the file still counts). The PUT accepts each
   field on its own, like the keys; the card's form marks both boxes `required` and sends both.
6. **`connect` contract (the test seam).** Order: nothing usable → `RuntimeError` with exactly
   "Add your Google client ID and secret first, under Your YouTube channel in Settings." before any
   thread starts; then today's "already open" check. The flow is built in `connect`, before it
   returns, positional like today: `InstalledAppFlow.from_client_config(client_config, SCOPES)` or
   `InstalledAppFlow.from_client_secrets_file(str(config.credentials_path), SCOPES)`. The
   `youtube-connect` thread only runs `flow.run_local_server(...)` (same arguments as today) and
   saves the token. Tests patch `app.youtube.InstalledAppFlow` and join `youtube._connect_thread`
   so no thread outlives a test. A malformed `credentials.json` is not handled specially (rare;
   saving the pair, which wins, is the way out).
7. **The client config, pinned** (checked in the installed google-auth-oauthlib 1.5.0:
   `helpers._REQUIRED_CONFIG_KEYS` is `auth_uri`, `token_uri`, `client_id`; `Flow.fetch_token`
   reads `client_secret`; `run_local_server` sets its own redirect URI):
   `{"installed": {"client_id": …, "client_secret": …, "auth_uri":
   "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token"}}`,
   the values a downloaded Desktop-app `credentials.json` holds.
8. **Routes:** status, connect and disconnect answer `{**youtube.status(config), "can_connect":
   youtube.can_connect(config)}`. The practice server keeps stubbing `status`/`connect`/
   `disconnect`; `can_connect` stays real, so a walk sees `false` until the pair is saved.
9. **Home check wording order:** connected → today's sentence (the saved token carries its own
   client, so a connected channel works without the details). Not connected and `can_connect`
   false → the details sentence, even when `needs_reconnect` (Reconnect cannot work without them).
   Otherwise today's sentences.
10. **Card states.** `can_connect` false → the form replaces Connect/Reconnect whatever its label;
    Disconnect is unaffected. Status unavailable → today's "Check again", no form. The
    `youtube-connect` id is always on the page while the card shows: on the Connect button when it
    shows, on the form when that shows instead (help "Show me" for both articles targets it;
    `highlightElement` does nothing on a missing id).
11. **Refused-value tests:** the ID sentence contains ".apps.googleusercontent.com", so bad IDs in
    `test_a_refused_value_is_never_saved_or_repeated`-style checks must not have that as a
    whitespace-separated piece.
12. **No vitest this sprint**: the spec lists backend tests only; the UI is proven by the walks.
13. **Review (fresh `sol62-xhigh`, 7 findings).** Accepted: one `youtube-connect` id on a wrapper
    that stays mounted (replaces decision 10's placement; Show me never pulses a node about to be
    swapped), the first-run hint says save then Connect, and the keys 500 sentence says "could not
    save your changes". Declined: the client ID in the OAuth prompt's printed URL (public by design,
    "not a secret" above, the same line Shortsmith printed with `credentials.json`, and the fallback
    when the browser does not open); polling for a fresh token on Reconnect while still connected
    (that behaviour predates Y1; the save notice now says the current connection stays); moving the
    setup page's budget form (outside Scope; the form's own Enter/validity handling was walked); a
    thread-id assertion in the flow test (where, not what).
14. **Manager additions in the fix round:** a notice after Save (connected or not); the "not finished
    yet" message says a wrong client ID or secret also ends there and points to Change Google sign-in
    details (a wrong secret fails after the browser says the sign-in completed); `_run_connect`
    warns with the exception class only (OAuth errors can carry the provider's response text); the
    row hint puts connected first.
15. **Codex.** Coder and reviewer ran `sol62-xhigh` with "weekly limit 11% → 10% left" warnings and
    no hooks dialog. After the 10% warning the coder's footer showed GPT-6-Luna medium, so the fix
    round may have run there; the manager read every fix-round line and walked it.

## Done (Y1, 2026-11-29, manager t10h)

- Settings and the setup guide ask for the Google client ID and secret when connecting is not yet
  possible, save them to `.env` through `PUT /settings/keys`, then offer Connect. An existing
  `credentials.json` keeps working; the saved pair wins when both exist.
- A refused Connect or Disconnect shows the server's sentence; Home's check names the missing details.
- Tests: 236 passed (7 new tests, 24 cases, in `test_youtube_sign_in.py`; plus conftest, no-secret and status-shape
  updates). `pnpm check` 0/0, `pnpm build` done.
- Walk on 8486 (headless Chromium over CDP, fresh practice server per part): Settings 18/18 and
  setup 10/10 checks; neither pasted value in 466 response bodies or on any page. The owner's
  `.env` and `credentials.json` were untouched (same mtime and size before and after).
- **Restart the app**: new Config fields (`google_client_id`, `google_client_secret`,
  `credentials_path`); until then the new page shows the details form on the old server.
