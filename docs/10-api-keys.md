# Feature: API keys in Settings

Owner's request (2026-11-29): "would it be possible to configure api keys within the
settings too please", then "get it done" (no further questions). Today every key lives only
in the repo-root `.env` and is read once at start, so a new key means editing a hidden file
and restarting. This reverses the old rule "keys never go in the app" (docs/08-providers.md,
help article `other-providers`, `MediaChoices.svelte`).

## Intent

Settings gets an "API keys" card where the user pastes the Gemini, OpenRouter, Sunra and
OpenAI keys and the OpenAI-compatible server address. Saving writes `.env` and the running
app uses the new key at once, with no restart.

Goals: paste a key, save it, and it works immediately. The page shows only whether each key is
saved, never the key itself. Every "add X to the .env file" sentence points to Settings
instead.
Non-goals: YouTube (it keeps its Connect button and `credentials.json`); removing a key (paste a
new one, or revoke it at the provider); checking a key with a live call (the existing free Gemini
check on the home page covers Gemini); changing `start.command` / `start.bat` (the first-start
Gemini prompt still works and writes the same file).
Anti-goals: a key in any response, log line, error message, test, fixture or doc; a test or
the practice server writing the owner's real `.env`; a new dependency.

## Approaches (picked: A)

- **A. Keys stay in `.env`; Settings writes it and updates the shared `Config` in place.**
  One store, so `start.command`, the docs and a manual edit all still work. The web routes
  and the worker share one `Config` (`app.state.config`), and every Google, Pydantic AI and
  provider client is built per call from it, so an in-place update reaches everything.
- B. Keys in the SQLite Settings row. Rejected: `GET /settings` returns that row as it is
  (secrets would leak or need filtering everywhere), and there would be two stores to keep in
  step with `.env`.
- C. Keep `.env` only, with a help article. Rejected: that is what the owner asked to change.

## Backend

**`app/config.py`**
- New field `env_path: Path = REPO_ROOT / ".env"`: the file keys are saved to. Tests and
  `tests/practice_server.py` set it to a file inside their temp data folder (see Tests).
- `save_keys(config: Config, values: dict[str, str]) -> None`. The keys of `values` are Config
  field names (`gemini_api_key`, `openrouter_api_key`, `sunra_api_key`, `openai_api_key`,
  `openai_base_url`). The `.env` name is the field name in upper case. For each one, replace
  its `NAME=` line, or add it at the end if there is none. Keep every other line exactly as it
  was, comments included. Saving Gemini also drops any `GOOGLE_API_KEY=` line, so only one
  Gemini key is left. Write to a temp file in the same folder, `chmod 0600`, then
  `os.replace`, so a crash never leaves a half-written `.env`. After the file is written,
  set the same values on `config` (`SecretStr` for keys, `str` for the URL).

**New `app/api/keys.py`** (registered with the other routers under `/api`):
- `GET /api/settings/keys` returns `{"gemini": bool, "openrouter": bool, "sunra": bool,
  "openai": bool, "openai_base_url": str}`. Each bool says whether that key is set. The base URL
  is not a secret.
- `PUT /api/settings/keys` takes any subset of `gemini`, `openrouter`, `sunra`, `openai`
  (key text) and `openai_base_url`. A missing or null field is left alone. It returns the same
  shape as GET.
  - Values are stripped. A key must be 8–500 characters from `A-Z a-z 0-9 . _ ~ + / = : -`.
    Anything else (an empty value, a space, a newline, quotes, `#`) is a 422 with one plain
    sentence, e.g. "That doesn't look like an API key. Paste only the key itself." The URL
    must start with `http://` or `https://` and contain no whitespace. **No error message ever
    contains the value.** Nothing is written unless every given field is valid.
  - **Host guard:** if `request.url.hostname` is not `127.0.0.1` or `localhost`, return 403
    with "Keys can only be changed from this computer." This blocks a DNS-rebinding page that
    could otherwise point `openai_base_url` at its own server and receive the OpenAI key.
    A cross-site PUT is already blocked by the browser's preflight, since the app sends no
    CORS headers.

**Messages that name `.env`** should name Settings instead:
- `api/status.py` Gemini: when no key is set, "No Gemini key yet. Add it in Settings, under
  API keys." When Google rejects it, "Google did not accept your Gemini key. Check it in
  Settings, under API keys." Neither mentions a restart.
- `providers.no_key_message`: "No OpenRouter key was found. Add it in Settings, under API keys,
  or turn practice mode on to try it for free." Delete `providers.key_name` if nothing uses it
  any more.

## Frontend

- New `lib/components/ApiKeys.svelte`, a card on the Settings page with `id="api-keys"`,
  placed right after "Your YouTube channel". It has one row per key: "Gemini (Google) — needed
  to make videos", "OpenRouter", "Sunra", "OpenAI, or a server that works like it". Each row
  shows a "Saved" or "Not set" badge and a `type="password"`, `autocomplete="off"` box that
  starts empty. Below the OpenAI row is a text box for the server address, filled with the
  current value. One Save button sends only the boxes that were filled in or changed, then
  clears the key boxes and shows "Saved." It uses the "What is this?" help for the new
  `api-keys` article (through `Field`).
- `lib/api.ts`: `getKeys()` and `saveKeys()`. `lib/types.ts`: `KeyStatus`.
- `MediaChoices.svelte`: replace "Keys never go in the app: add … to the .env file …" with
  a pointer to the API keys card.
- `SystemChecks.svelte`: when the Gemini check fails, add a link to `/settings#api-keys`.
- `help_articles.json`: new article `api-keys`. Keys are saved in the `.env` file on this
  computer, never shown again, and work at once. Gemini is needed for everything. The others
  are only needed when Advanced settings picks that company. Practice mode needs no key. Also
  update the `system-check` and `other-providers` bodies, which currently say to edit `.env`
  and restart.

## Docs

`docs/02-architecture.md`: the routes list gets `GET/PUT /settings/keys`, and the line for
`config.py` says it saves keys too. `docs/08-providers.md`: remove "never in the app", say keys
are pasted in Settings or written to `.env`, and change the no-key sentence. `AGENTS.md` is
unchanged: agents still never open `.env`.

## Tests (few, behavioural, no network; never the real `.env`)

`tests/conftest.py` `make_config` defaults `env_path` to `data_dir / ".env"`, and
`tests/practice_server.py` sets it inside its temp folder. A test or walk-through that can
reach `REPO_ROOT / ".env"` is a bug. The tester asserts this with one test: `make_config(...)`
gives an `env_path` under `data_dir`.

- PUT saves to the temp `.env`: an existing `GEMINI_API_KEY=` line is replaced, a comment and
  an unrelated `FOO=bar` line are kept unchanged, a missing `SUNRA_API_KEY` is added,
  `GOOGLE_API_KEY=` is dropped when Gemini is saved, and the file mode is `0600` (skip the mode
  check on Windows). Only the given fields change.
- The running app uses the new key without a restart: after the PUT,
  `providers.client("openrouter", practice=False, config=app.state.config)` sends the new key
  in its Authorization header (inspect the built client; send no request), and
  `GET /api/status` no longer gives the no-key Gemini message (`media.check_key` patched).
- GET returns the five fields only. No response from GET/PUT keys, `GET /api/settings` or
  `GET /api/status` contains the key text. Extend the existing no-secret test.
- Refused input (an empty key, a key with a space, a key with a newline, a non-http URL) gives
  422, a body that does not contain the value, and an unchanged `.env`.
- Host guard: a PUT through `TestClient(app, base_url="http://evil.example")` gives 403 and an
  unchanged `.env`. `http://127.0.0.1` and `http://localhost` succeed.
- The no-key messages for Gemini and for a provider name Settings, not `.env`.

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md, with one change from the owner on
2026-11-29: **the coder is Codex `sol62-xhigh`, not Muse**. The tester is `opus-xhigh`. The
reviewer is a fresh `sol62-xhigh`, a separate worker from the coder. There is one fix round,
the commit is local only (`K1: API keys in Settings`), and nothing is pushed. Work contract
first: check the interfaces above against the code and write any differences under "Manager
decisions" before the tester starts.

- **K1 (one sprint, backend and frontend):** `app/config.py`, `app/api/keys.py` (new),
  `app/main.py` (router registration only), `app/api/status.py`, `app/providers/__init__.py`,
  `app/help_articles.json`, `tests/conftest.py`, `tests/practice_server.py`, the tests, and
  `frontend/src/lib/{api.ts,types.ts}` plus the components named above,
  `routes/settings/+page.svelte`, and the two docs.
- Gates: `cd backend && uv run pytest -q`; `cd frontend && pnpm check && pnpm build`. The
  build swaps the owner's live page at once (memory: build gate).
- The reviewer walks it on `PRACTICE_PORT=8486`, run by the manager as an hc terminal. Before
  the walk, confirm the practice server's `env_path` is inside its temp folder. The walk:
  Settings shows the API keys card (Gemini "Saved", because of the fake key, and the others
  "Not set"); paste an OpenRouter key such as `test-key-12345678` and save, after which it shows
  "Saved", the box is empty, and reloading still says "Saved"; paste a key with a space and the
  plain error appears; change the server address and it is kept after a reload; nowhere on the
  page or in the network responses does the pasted text appear; the help "What is this?"
  opens the new article.

No paid calls and no real provider calls. When finished, add a 10-line "Done" note here and
report to `t5d` with "restart the app" (new route, new Config field).

## Left to the builder

Exact copy, badge styling, and whether the Save button sits per row or once per card (one per
card is the default above).

## Manager decisions

Checked against the code on 2026-11-29 (manager t8w) before any test was written.

1. **Workers.** Tester `opus-xhigh`, coder Codex `sol62-xhigh` (owner's change), reviewer a
   separate fresh `sol62-xhigh`.
2. **More `.env` sentences than listed above; all point to Settings, none says restart:**
   - `providers.ok()` on 401/403: "{Name} did not accept the key. Check it in Settings, under
     API keys."
   - `status._provider_checks`, practice on and no key: "No {Name} key was found. Add it in
     Settings, under API keys, before you turn practice mode off; practice mode needs no key."
   - After these, nothing uses `providers.key_name`: delete it.
3. **Old wording in existing tests is the tester's to update** (not the coder's):
   `test_providers.py::test_without_practice_mode_a_missing_key_stops_before_any_request`
   (it matches `SUNRA_API_KEY` / `OPENAI_API_KEY` in the message), the 401/403 rows of
   `test_providers.py::test_a_provider_refusal_becomes_one_plain_sentence`, and
   `test_providers_app.py::test_status_checks_each_provider_key_in_use_without_calling_it`.
4. **Host guard vs `TestClient`.** The shared `client` fixture talks to `http://testserver`, which
   the guard refuses. Tests that PUT keys use
   `TestClient(create_app(config), base_url="http://127.0.0.1")`. GET is not guarded (it holds no
   secret), so `test_api.py::test_no_secret_in_any_response`, which walks every GET route through
   OpenAPI, covers `GET /settings/keys` by itself; its client moves to `base_url="http://127.0.0.1"`
   so it can PUT keys too.
5. **Validation lives in the route, not in pydantic constraints.** A pydantic failure goes through
   `main._plain_validation_error` ("Please check the form — gemini: String should match pattern
   …"), not the plain sentence. The body model is plain `str | None` fields; the route strips,
   checks every given field, then raises `HTTPException(422, …)`. The sentence may name which key
   ("That doesn't look like a Sunra key. …") but never contains the value. "A key with a newline"
   in tests means a newline in the middle (`"abcd1234\nFOO=bar"`): a trailing one is stripped.
6. **`.env` lines.** A line belongs to `NAME` when the text before its first `=`, stripped and
   without a leading `export `, is `NAME`. Every such line is replaced in place (so a duplicate can
   never keep the old value, which would win on restart); `NAME=value` is appended only when there
   is none. A missing file is created (the practice server's temp folder has none).
7. **No `getKeys()` / `saveKeys()` in `api.ts`.** Every page calls `api.get` / `api.put` directly,
   and a helper with one caller breaks the AGENTS.md rule. `ApiKeys.svelte` calls
   `api.get<KeyStatus>('/settings/keys')` and `api.put<KeyStatus>('/settings/keys', changed)`;
   `types.ts` gets `KeyStatus`.
8. **"What is this?"** `Field` takes a help string and shows it inline; it cannot open a drawer
   article. The card's `Field` help is a two-sentence version of the article. The `api-keys`
   article lives in the Help drawer: `pages` `["/settings", "/", "/setup"]`,
   `show_me: {href: "/settings", highlight: "api-keys"}`. The walk checks both.
9. **Links to the card use `/settings?highlight=api-keys`**, the app's existing scroll-and-pulse
   (Help's "Show me"), not `#api-keys`. `SystemChecks` shows that link under any key check that is
   not ok (gemini, openrouter, sunra, openai): the same one line as Gemini only.
10. **The card is its own `<section class="card" id="api-keys">` with its own `<form>`**, right
    after "Your YouTube channel", outside the settings `<form>` (no nested forms) and outside
    `{#if form}`, so the highlight finds it at once.
11. **Never the real `.env`.** `make_config` sets `env_path=data_dir / ".env"`. The practice server
    sets `env_path` inside its temp folder and passes empty provider keys like `make_config`, so a
    key exported in the shell never shows "Saved" in a walk. The tester also extends the conftest
    audit guard to the `os.rename` event (destination `args[1]`): `os.replace` raises it, and today
    only `open` is guarded.
12. **Skipped:** a lock around concurrent saves (one person, one laptop); README (still true: the
    keys live in `.env`).
13. **Review (five findings).** Accepted: the address is refused on PUT when it carries a user or
    password, a query or a fragment (one fixed sentence; an old address is not hidden from GET);
    "Saved." shows only until the next edit; the card builds its changed payload once. Declined:
    replacing a provider's own refusal text with a fixed sentence (P1 design, before K1; the
    401/403 branches already never quote the provider, and the other messages are what tells the
    person what went wrong); moving the Advanced pointer above its heading (the walk step's wording,
    not the spec).

## Done (2026-11-29, K1)

- Settings has an "API keys" card after "Your YouTube channel": Gemini, OpenRouter, Sunra, OpenAI
  and the OpenAI server address. Badges say Saved / Not set; a saved key is never shown again.
- `GET/PUT /api/settings/keys` (`api/keys.py`); `config.save_keys` rewrites `.env` atomically at
  0600, keeps every other line, drops `GOOGLE_API_KEY` on a Gemini save and updates the shared
  `Config`, so a new key works at once. PUT is loopback only (403); bad values get a plain 422
  that never repeats them; the address refuses a user, password, query, fragment or `${`.
- Every "add it to .env, then restart" sentence now points to Settings: status checks, provider
  no-key and 401/403 errors, Advanced help, help articles; new `api-keys` article; failing key
  checks link to `/settings?highlight=api-keys`. `providers.key_name` deleted.
- Gates: 170 backend tests (21 cases in `test_keys.py`), vitest 74, `pnpm check` 0/0, build ok.
  Tests and the practice server save keys in their temp folder; the audit guard also blocks
  renames onto the real `.env`, whose size and time were unchanged throughout (checked by stat).
- Reviewer's Chrome walk on 8486 passed; five findings, three fixed, two declined (decision 13).
- The owner's app needs one restart for the new route (the build already swapped the page).
