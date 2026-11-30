# Feature: the wording steps on OpenRouter too

Wording steps now run on all five providers, chosen from each provider's own list with prices: see `docs/15-model-picker.md`.

Owner (2026-11-30): "openrouter isn't only for the content but also the other agents too and
right now this isn't setup, i'm very disappointed."

docs/08 listed "text agents on other providers" as a non-goal. That was the planner's call, not
the owner's, and it was wrong. This feature reverses it.

API facts: `docs/research-providers.md` §A4 (2026-11-30). It wins over memory and over this doc.

## Intent

Each of the four wording steps (planner, reviewer, analyst, helper) can run on Google or on
OpenRouter. You choose this per step in Advanced settings, beside its model and effort. On
OpenRouter any model id works, such as `anthropic/…` or `openai/…`, because each OpenRouter answer
carries its own cost and the ledger records that. When nothing runs on Google, the app no longer
asks for a Gemini key.

Goals: a whole video (plan → clips → review) with planner and reviewer on OpenRouter; the helper
and analyst on OpenRouter; correct cost rows; plain errors when the key is missing.
Non-goals: Sunra or OpenAI-compatible text agents (the owner named OpenRouter; the OpenAI one is
the same few lines when wanted); a model picker or catalogue; streaming.
Anti-goals: a provider plug-in layer; a second way of recording costs.

## Approach (picked: A)

- **A. Pydantic AI's own `OpenRouterModel`** (picked). It is in the installed 2.71. It maps video
  `BinaryContent` to OpenRouter's `video_url`, the shared `thinking` setting to `reasoning.effort`,
  and `usage.cost` to `provider_details["cost"]`. Cost: one extra package (`openai`, through the
  `openrouter` extra), which is the official path.
- B. Hand-written httpx chat calls like `providers/openrouter.py` — rejected: we would rebuild
  structured output, retries and message mapping that the agent library already does.
- C. `OpenAIChatModel` pointed at OpenRouter — rejected: no `video_url`, so no reviewer.

## Backend

- `pyproject.toml`: `pydantic-ai-slim[google,openrouter]==2.71.0`; refresh `uv.lock`.
- `Settings` gets 4 columns, added by `db.init_db` like earlier ones: `planner_provider`,
  `reviewer_provider`, `analyst_provider`, `helper_provider`. Each is `google|openrouter`, default
  `google`.
- `api/settings.py`: `<role>_provider: Literal["google", "openrouter"] | None`. Any other value
  is a 422. The price check on `<role>_model` applies only while that role's provider, as it will
  be after this save, is `google`. An OpenRouter role accepts any non-empty id.
- `costs.PRICES` gains `google/gemini-4-hydrogen` and `google/gemini-4-argon`, priced as their
  Google twins (the same `PRICES.update` as the media twins).
- `agents/base.py`:
  - `build_model(role, settings, config)` returns `OpenRouterModel(id,
    provider=OpenRouterProvider(api_key=…))` for an OpenRouter role and today's `GoogleModel`
    otherwise. Do not send app name or URL headers.
  - With no OpenRouter key, it raises before any request, using `providers.no_key_message("openrouter")`.
  - Model settings become plain `ModelSettings(thinking=effort)` for both providers.
  - Cost of an OpenRouter run: the sum of `provider_details["cost"]` over **every**
    `ModelResponse` in `result.all_messages()`. A run can make more than one request, such as an
    output-validation retry. That sum goes in as `costs.record(..., cost_usd=…)`.
  - If any response has no cost, record the whole run from the price table if the id is listed.
    If it is not listed, record `TEXT_CALL_RESERVE_USD` with " (OpenRouter gave no cost; estimated)"
    added to the reason. `# ponytail:` comment; this should not happen (research §A4).
  - Google runs are recorded exactly as today.
- `agents/reviewer.py`: when `reviewer_provider == "openrouter"`, always send `BinaryContent`
  inline whatever the size. Never call `_upload`, which is Google's file store. Add a `# ponytail:`
  ceiling: a very large final video goes as base64 in one request. If a model refuses it, make a
  smaller copy with ffmpeg for the review.
- Practice mode: agents call for real on either provider, as today (architecture, "Media and
  practice mode": cents, and they make the practice run meaningful). The test override still
  wins in `run_agent`, so `tests/practice_server.py` needs no change.
- `api/status.py`:
  - The OpenRouter check also counts the four role providers. A missing key is **not ok even in
    practice mode** while any role is on OpenRouter. The message names why: "…the wording steps
    run on OpenRouter, even in practice mode."
  - The Gemini check appears only while something uses Google (any role or media provider is
    `google`). Otherwise it is left out of `checks`.
- `help_articles.json`: the models article says a wording step can run on OpenRouter with any
  model id; it is billed what OpenRouter reports. Say that the reviewer needs a model that watches
  video.

## Frontend

- `lib/types.ts`: the four `<role>_provider` fields.
- `lib/providers.ts`: `AgentRole`; `agentProviderChoices()` returns `['google', 'openrouter']`;
  `switchAgentProvider(role, provider)` returns only that role's `{<role>_provider,
  <role>_model}`. Default models:

| Role | Google | OpenRouter |
|---|---|---|
| planner | `gemini-4-hydrogen` | `google/gemini-4-hydrogen` |
| reviewer | `gemini-4-argon` | `google/gemini-4-argon` |
| analyst | `gemini-4-hydrogen` | `google/gemini-4-hydrogen` |
| helper | `gemini-4-hydrogen` | `google/gemini-4-hydrogen` |

- `routes/settings/+page.svelte`, wording rows: a provider select before each model box (labels
  from `PROVIDER_LABELS`). Changing it calls `switchAgentProvider`. Send the four fields in the
  save body. While the reviewer is on OpenRouter, add one hint line: "The reviewer sends the whole
  video to OpenRouter. Pick a model that can watch video." While any role is on OpenRouter, change
  the section intro so it does not say every name must be priceable: OpenRouter names are billed
  what OpenRouter reports.
- `SystemChecks.svelte` and setup must cope with no `gemini` check in the list.

## Docs

`docs/02-architecture.md` (agents: a role runs on Google or OpenRouter; cost from the answer);
`docs/08-providers.md` (the non-goal line points here); `README.md` if it says the agents are
Gemini-only.

## Tests (few, behavioural, no network; never the real `.env`)

1. `build_model` gives an `OpenRouterModel` with the role's id for an OpenRouter role, and a
   `GoogleModel` otherwise. With no OpenRouter key it raises the plain message, and no request is
   made.
2. An OpenRouter run through `run_agent` against a canned chat-completions answer: the tester
   picks the seam (an `httpx.MockTransport` client into the provider, or a monkeypatch). Nothing
   leaves the process. Check one cost row: the role's model id, `cost_usd` = the sum over two
   responses (an output retry), stage right.
3. A missing `usage.cost`: a listed id is priced from the table; an unlisted id records the
   reserve with the "estimated" reason.
4. Reviewer on OpenRouter with a file above `INLINE_LIMIT_BYTES`: the content is `BinaryContent`,
   and Google's upload is never called.
5. Settings PUT: an OpenRouter role saves an unpriced id; a Google role still gets 422 for it;
   switching the provider and model in one PUT works; `planner_provider="sunra"` gets 422.
6. Status: a role on OpenRouter with no key and practice on gives an OpenRouter check that is not
   ok. With every role and media provider off Google, there is no `gemini` check.
7. Old-DB upgrade: the new Settings columns appear on an old database (extend the existing
   old-DB test the way earlier columns did).
8. Vitest: `switchAgentProvider` touches only its own role; the defaults match the table.

## Execution — for the manager

Same loop as `docs/03-execution.md` and CLAUDE.md. One sprint, **O1**, backend and frontend.
- **Workers.** Tester `opus-xhigh`. Coder: Muse's weekly limit reset on 30 Nov, so
  `wonder-full-max`. If its screen shows a usage limit, use `opus-max`. Reviewer: a fresh
  `sol62-xhigh`. Codex had about 10% weekly left until 2 Dec and quietly drops to GPT-6-Luna near
  the limit, so read its footer first. If it is limited or not on 6.2-Sol, use a fresh
  `opus-xhigh`. Record the choice under Manager decisions. The coder may read beside the tester
  and writes tested code after "tests final".
- **Contract first:** check the interfaces above against the code and write any differences under
  "Manager decisions". Then commit this plan and the research §A4 edit:
  `Plan: the wording steps on OpenRouter too`.
- **Scope:** backend `pyproject.toml`, `uv.lock`, `app/{models,costs}.py`,
  `app/agents/{base,reviewer}.py`, `app/api/{settings,status}.py`, `app/help_articles.json`, the
  tests; frontend `lib/{types,providers}.ts` (+ test), `routes/settings/+page.svelte`,
  `lib/components/SystemChecks.svelte` if needed; docs listed above.
- **Gates:** `cd backend && uv sync && uv run pytest -q`; `cd frontend && pnpm check && pnpm build`.
  The build swaps the owner's live page (memory: build gate); self-checks use a scratch build on
  8487.
- **Reviewer walk on `PRACTICE_PORT=8486`,** run by the manager as an hc terminal:
  1. Settings → Advanced: each wording row has a provider select. Switching the planner to
     OpenRouter fills `google/gemini-4-hydrogen` and leaves the other rows alone.
  2. Save an OpenRouter planner with `anthropic/claude-sonnet-5-5`: saved; reload, still there.
     The same id on a Google row is refused with the plain message.
  3. Reviewer on OpenRouter shows the watch-video hint.
  4. With no OpenRouter key, the Home checks show OpenRouter not ok, even in practice mode.
  5. Everything on OpenRouter: there is no Gemini check, and nothing breaks on Home or in setup.
  6. A practice video still plans and reviews (the practice server's scripted agents).
- **No real OpenRouter call** in this sprint. The owner runs the first real one.
- Commit locally (`O1: the wording steps on OpenRouter too`), **do not push**, add a 10-line
  "Done" note here, and report to `t5d`. Say "restart the app" (new package and columns).

## Left to the builder

Exact copy; where the provider select sits in the row (left of the model box, or above it on small
screens).

## Manager decisions

Contract checked against the code on 2026-11-30 (manager t114). Where this list and the sections
above differ, this list wins.

1. **Dependency done up front.** The manager changed `pyproject.toml` to
   `pydantic-ai-slim[google,openrouter]==2.71.0` and ran `uv lock` and `uv sync` before the workers
   started (adds `openai` 3.60.0 and `jiter`), so tester and coder import the same library. It goes
   in the O1 commit.
2. **`app/db.py` is in scope:** the four `<role>_provider` columns go in `_NEW_COLUMNS["settings"]`
   as `VARCHAR NOT NULL DEFAULT 'google'`.
3. **Missing key message.** Not `providers.no_key_message`: its "or turn practice mode on" advice is
   wrong for wording steps, which call for real in practice mode. One constant in
   `app/agents/base.py`, `NO_OPENROUTER_KEY = "No OpenRouter key was found. Add it in Settings, under
   API keys. The wording steps set to OpenRouter need it, even in practice mode."` `build_model`
   raises `RuntimeError(NO_OPENROUTER_KEY)`. The status check uses the same text for its not-ok
   OpenRouter check while a role is on OpenRouter. With only media on OpenRouter it stays as today.
4. **Settings PUT checks each role as it will be after the save**, whenever that role's provider or
   model is in the body. Google: the model must be in `costs.PRICES` (today's 422 message).
   OpenRouter: the model must contain `/`, because Pydantic AI refuses an OpenRouter id without the
   maker in front, at run time; otherwise a 422 that names OpenRouter and Advanced settings. So a PUT
   that only switches a role back to Google while it holds an unpriced id is a 422. Media fields
   keep today's check.
5. **Names in `base.py`:** import `OpenRouterModel` (`pydantic_ai.models.openrouter`) and
   `OpenRouterProvider` (`pydantic_ai.providers.openrouter`) at module level under those names, and
   build `OpenRouterProvider(api_key=key)`, so a test can wrap `app.agents.base.OpenRouterProvider`.
   An OpenRouter cost row also carries the run's `result.usage` input and output tokens.
6. **Test seam, checked by the manager with no network.** Wrap `app.agents.base.OpenRouterProvider`
   so it also passes `http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler))`.
   `httpx2` is the client the new `openai` package uses; a plain `httpx` client works but warns. A
   canned answer needs `id`, `object: "chat.completion"`, `created`, `model`, `provider`,
   `choices[0]` (`index`, `finish_reason`, `native_finish_reason`, `message`) and `usage`
   (`prompt_tokens`, `completion_tokens`, `total_tokens`, `cost`). For `google/…` ids structured
   output is a tool call to `body["tools"][0]["function"]["name"]`; for `anthropic/…` ids, which
   always think, Pydantic AI asks for JSON text through `response_format` instead (the tester's
   note). Two answers where the first fails validation give an output retry. In the check, each response's `provider_details["cost"]` held its own
   `usage.cost`; `thinking="xhigh"` went out as `reasoning: {"effort": "high", "enabled": true}`; a
   video `BinaryContent` went out as a `video_url` part; no `X-Title` or `HTTP-Referer` header.
7. **Free models:** Pydantic AI drops a `usage.cost` of 0 (`if cost := usage.cost`), so a free
   model's answer counts as "no cost" and is recorded from the table or as the estimate. That
   overstates and never understates; accepted.
8. **Help:** there is no "models" article. Update `advanced-settings` and `other-providers` as the
   Backend section says, and fix the sentences that would become false: `api-keys` ("only need an
   OpenRouter … key if you … turn practice mode off") and `system-check` (the Gemini check shows
   only while something uses Google). Keep the ids and keywords.
9. **Practice server unchanged.** `build_model` checks the key before the test override applies, so
   on the practice server a role on OpenRouter fails until a key is saved. The walk does step 4
   first, then saves a fake OpenRouter key under Settings → API keys. That lands in the practice
   temp folder's `.env`, and every agent there is scripted, so nothing is sent.
10. **Frontend, per the planner's note (2026-11-30):** docs/15 replaces this UI with a model picker,
    so keep it minimal: a provider select plus today's text box, no other polish. Do not touch the
    `openai` provider value or the `OPENAI_*` config. A server not yet restarted answers without the
    `<role>_provider` fields; treat a missing one as `google`, as `charactersAllowed` does.
11. **Launchers unchanged:** `start.command` asks for the Gemini key only on first start, when every
    default is Google.
12. **Skipped:** plain wording for OpenRouter HTTP errors on a wording step (rejected key, no credit,
    busy). The video page shows the first line of Pydantic AI's error, as it does for Google's agent
    errors today. Add it if the owner's first real run shows a confusing one.
13. **Workers:** tester `opus-xhigh`. The Muse coder (`wonder-full-max`) stopped at once on "Usage
    limit reached … reset at 4:00 AM", so the coder is `opus-max`, as planned for that case.
    Reviewer: a fresh `sol62-xhigh`; its footer read "GPT-6.2-Sol xhigh", with no limit notice.
14. **Review, one round.** Accepted: the missing-key sentence now reaches Help answers and "Describe
    it in a sentence" (a `NoOpenRouterKey` error, a 409 from both routes, shown by both screens); a
    Google wording row refuses an id with `/`, because the `google/…` twins are in the price table;
    setup step 1 no longer says "These three"; the no-cost test names its expected branch; the old-DB
    check joined the existing one in `test_providers_app.py`. Declined: switching the reviewer's
    provider while a big Google review runs (rare; that review fails and Retry works), and model names
    in the video's Cost tab (never shown there; the ledger rows carry them; outside this minimal UI).

## Done (2026-11-30, O1, manager t114)

- Each wording step (planner, reviewer, analyst, helper) runs on Google or OpenRouter, chosen in
  Advanced settings beside its model and effort; on OpenRouter any id with its maker in front works.
- An OpenRouter run is recorded at OpenRouter's own cost, summed over every answer (retries too);
  with none, from the price table or a $0.05 estimate marked as such in the reason.
- The reviewer sends the whole video inline on OpenRouter and never uses Google's file store.
- Home and setup ask for the OpenRouter key even in practice mode while a step uses it, and drop the
  Gemini check when nothing runs on Google. Help answers and recipe filling show the same sentence.
- Gates: backend 244 passed (8 new, all offline), vitest 189, svelte-check clean, build done. Walk on
  8486: all six steps passed; a practice video with every step on OpenRouter reached approval.
- No real OpenRouter call was made; the owner makes the first. Open: how big an inline video Gemini
  through OpenRouter takes (research §A4). Restart the app: new `openai` package, four new columns.
