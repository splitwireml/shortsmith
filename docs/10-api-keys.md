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

(Filled in by the manager.)
