# Model discovery research: OpenRouter, Sunra, OpenAI, OpenAI-compatible servers

Date: 2026-11-30. For the searchable model picker. Only public unauthenticated GETs to
catalog endpoints were made, plus reading docs and the installed Pydantic AI 2.71 source.
No key was sent, no paid call was made, no project detail was sent.
Marks: **CONFIRMED** = seen in docs or in a live public response. **UNCONFIRMED** = not seen.
Live response sizes are from 2026-11-29/30 and change as catalogs change.
Context already known (not repeated): docs/research-providers.md sections A, B, C, A4.

## Headline facts (surprises first)

1. **OpenRouter `/models` works with no key, but its own docs say a key is required.** The
   OpenAPI page lists a bearer scheme and a 401 "Missing Authentication header"; the live GET
   returned 200 with no header. The docs and the live service disagree. CONFIRMED (both).
2. **`GET /models` returns text-output models only by default** (475 rows). Images, video, speech,
   transcription, embeddings and rerank come only with `?output_modalities=...` (or `all`, 736 rows,
   1.2 MB). CONFIRMED.
3. **The default list holds 96 `:batch` clones and 10 `:free` clones** (ids like `openai/gpt-6.2-sol:batch`).
   Batch rows serve only `/api/v1/batches`, not chat. A picker must filter them. The `endpoints`
   query parameter does it server side (`endpoints=/api/v1/chat/completions` gave 379 rows). CONFIRMED.
4. **OpenRouter has server-side filters and free-text search.** Parameters seen working live:
   `q`, `endpoints`, `input_modalities` (video works although the docs enum omits it), `output_modalities`,
   `supported_parameters`, `model_authors`, `category`, `limit`/`offset`. CONFIRMED.
5. **OpenRouter has a real "video input" field:** `architecture.input_modalities` contains `"video"`.
   85 chat-capable models have it; 75 of those also list `tools` and `structured_outputs`. CONFIRMED.
6. **The maker of a model is only the id prefix before `/`.** There is no author field in a model row.
   `GET /providers` (124 rows) lists the routing hosts, a different thing. CONFIRMED.
7. **Sunra DOES offer text/LLM models** (84 of 267 catalog rows, e.g. `google/gemini-4-neon`,
   `openai/gpt-6.2-sol`) on a separate host `api-llm.sunra.ai`. They appear in the public
   `GET https://api.sunra.ai/v1/models` list with `metadata.is_llm: true`. Their prices are NOT in any
   public machine-readable source I found. CONFIRMED (list), UNCONFIRMED (LLM price source).
8. **Sunra `GET /v1/models` is public** (no key), 267 rows in one 332 KB call with `?limit=10000`
   (default page is only 10). `GET /v1/pricing` needs a key (401 seen); the per-endpoint price card
   `/v1/pricing/model/{model_id}/endpoint/{endpoint}` is public. CONFIRMED.
9. **OpenAI `GET /v1/models` has a `shutdown_date` field**, no pricing, no modalities. OpenAI has no
   machine-readable price or capability API; the pricing page says so. Prices exist only as a markdown
   page. CONFIRMED.
10. **OpenAI TTS: still no successor on `/v1/audio/speech`.** `tts-1`, `tts-1-hd`, `gpt-4o-mini-tts`
    shut down 2027-01-06. The one non-streaming way to get a whole audio file is **Chat Completions
    with `gpt-audio-1.5`** (`modalities:["text","audio"]`, `audio:{voice,format:"wav"}`), which returns
    base64 WAV in `message.audio.data`. Whether it reads a script verbatim is UNCONFIRMED. CONFIRMED (shape).
11. **No current OpenAI text model takes video.** Every model page checked says text+image in, and
    several say "Unsupported modalities: audio, video". Responses `input_file` has no video type.
    Pydantic AI refuses video `BinaryContent` for both OpenAI classes. CONFIRMED.
12. **GPT-6 models need `OpenAIResponsesModel` on api.openai.com:** Pydantic AI's own profile says
    Chat Completions rejects function tools while reasoning is on (verified live by the library, per its
    source comment). CONFIRMED (source comment).

---------------------------------------------------------------------------------------------

## A. OpenRouter discovery

Base `https://openrouter.ai/api/v1`. Docs read: https://openrouter.ai/docs/api-reference/models/get-models ,
https://openrouter.ai/docs/guides/overview/models , https://openrouter.ai/docs/api/reference/limits .

### A1. `GET /models`

**Key needed?** Live: no key, HTTP 200. CONFIRMED. Docs: spec says bearer required, 401 example. CONFIRMED
(docs). The models-overview page says the data is "freely available" and its examples send no header.
Treat as: works today without a key, not guaranteed by the spec.

**Envelope (live):** `{"data":[...], "total_count": 475, "links": {"next": null}}`. Paging is opt-in
(`limit` default 500, max 1000, `offset`); with neither, the whole list returns and `links.next` is null.
CONFIRMED (live + docs). `GET /models/count` -> `{"data":{"count":475}}` CONFIRMED live.

**Model row, real field names seen live (union over 475 rows):**
`id, canonical_slug, hugging_face_id, name, created, description, context_length, architecture,
pricing, top_provider, per_request_limits, supported_parameters, default_parameters, supported_voices,
knowledge_cutoff, expiration_date, links, endpoints` plus optional `alias_target, reasoning, benchmarks`.
- `created`: Unix seconds (int). `context_length`: tokens (int or null).
- `architecture`: `modality` (string like `text+image+video->text`), `input_modalities` (array of
  `text|image|file|audio|video`), `output_modalities`, `tokenizer` (e.g. `Gemini`, `GPT`), `instruct_type`.
- `top_provider`: `context_length`, `max_completion_tokens`, `is_moderated`.
- `endpoints`: array of request paths that serve the model (e.g. `/api/v1/chat/completions`,
  `/api/v1/responses`, `/api/v1/messages`, `/api/v1/completions`, `/api/v1/images`, `/api/v1/videos`,
  `/api/v1/batches`). Very useful to tell chat models from batch clones. CONFIRMED.
- `reasoning` (optional): `mandatory`, `default_enabled`, `default_effort`, `supported_efforts`
  (e.g. `["max","xhigh","high","medium","low"]`). CONFIRMED live.
- `expiration_date` (`YYYY-MM-DD` or null): live example `openai/gpt-5-image-mini` -> 2026-12-01. CONFIRMED.
- `alias_target`: rolling aliases whose id starts with `~` (19 rows), e.g. `~deepseek/deepseek-pro-latest`. CONFIRMED.
- `benchmarks` (optional, large: design arena, artificial-analysis scores). Inflates the payload. CONFIRMED.

**`pricing` (live key union):** `prompt, completion, image, audio, audio_output, image_output, image_token,
input_audio_cache, input_cache_read, input_cache_write, input_cache_write_1h, internal_reasoning,
web_search, overrides` (plus `request`, `discount` in the docs). **All values are strings, USD, per
token** (so `"0.000002"` = $2 per 1M tokens); `web_search` is USD per search; `image` is USD per input
image; `request` USD per request. CONFIRMED (docs list the unit per field; live values match the unit
for `openai/gpt-6.2-sol`: prompt `0.000002`, completion `0.00001`, matching OpenAI's $2 / $10 per 1M).
`overrides` is an array of conditional prices (`min_prompt_tokens`, `utc_start/utc_end`, `utc_days`).
The long-context example: gpt-6.2-sol doubles the prompt price above 272000 prompt tokens. CONFIRMED live.
Caveat seen live: `google/gemini-4-neon` shows prompt `0.000003` in the list, while its `/endpoints`
detail shows a `flex` tier at `0.0000015` and others. The list shows one tier only. CONFIRMED (observed).
The price filters `min_price`/`max_price` are documented in $ per 1M tokens, a different unit. CONFIRMED (docs).

**Query parameters (docs; those marked "live" I also tried):**
`output_modalities` (default `text`; values `text,image,embeddings,audio,video,rerank,decisions,speech,
transcription,all`) live; `input_modalities` live; `supported_parameters` (comma list) live; `endpoints`
(comma list, must serve all) live; `q` (name/slug search) live; `model_authors` (comma list) live;
`category` (programming, roleplay, marketing, ... academia) live (20 rows for `programming`);
`sort` (`newest`, `pricing-low-to-high`, `context-high-to-low`, ...); `context`; `providers`; `arch`;
`zdr`; `region`; `distillable`; `min_age_days`/`max_age_days`; price and benchmark range filters;
`limit`, `offset`; `use_rss`. Single model lookup: `GET /api/v1/model/{author}/{slug}` (docs; not tried).
CONFIRMED (docs); live where stated.

**Two trimmed live samples** (description and benchmarks cut):
```json
{"id":"google/gemini-4-neon","canonical_slug":"google/gemini-4-neon-20261118","name":"Google: Gemini 4 Neon",
 "created":1795006977,"context_length":1048576,
 "architecture":{"modality":"text+image+file+audio+video->text",
   "input_modalities":["audio","file","image","text","video"],"output_modalities":["text"],"tokenizer":"Gemini"},
 "pricing":{"prompt":"0.000003","completion":"0.000015","image":"0.000003","audio":"0.000003",
   "input_cache_read":"0.00000015","internal_reasoning":"0.000015","web_search":"0.014"},
 "top_provider":{"context_length":1048576,"max_completion_tokens":943718,"is_moderated":false},
 "supported_parameters":["include_reasoning","max_tokens","reasoning","reasoning_effort","response_format",
   "seed","stop","structured_outputs","temperature","tool_choice","tools","top_p"],
 "links":{"details":"/api/v1/models/google/gemini-4-neon-20261118/endpoints"},
 "endpoints":["/api/v1/chat/completions","/api/v1/completions","/api/v1/messages","/api/v1/responses"]}
{"id":"openai/gpt-6.2-sol","name":"OpenAI: GPT-6.2 Sol","context_length":1050000,
 "architecture":{"modality":"text+image+file->text","input_modalities":["file","image","text"],
   "output_modalities":["text"],"tokenizer":"GPT"},
 "pricing":{"prompt":"0.000002","completion":"0.00001","web_search":"0.01","input_cache_read":"0.0000001",
   "overrides":[{"min_prompt_tokens":272000,"prompt":"0.000004","completion":"0.000015"}]},
 "supported_parameters":["max_tokens","reasoning","reasoning_effort","response_format","structured_outputs",
   "tool_choice","tools","verbosity"],
 "reasoning":{"mandatory":true,"default_enabled":true,"supported_efforts":["max","xhigh","high","medium","low"],"default_effort":"medium"}}
```

### A2. Dedicated catalogs (all fetched live, no key, HTTP 200)

| URL | Rows | Bytes | Row shape |
|---|---|---|---|
| `/images/models` | 68 | 56,060 | `id,name,description,created,architecture{input_modalities,output_modalities},supported_parameters{...},supports_streaming,endpoints` |
| `/videos/models` | 30 | 28,540 | `id,canonical_slug,hugging_face_id,name,created,description,supported_resolutions,supported_aspect_ratios,supported_sizes,supported_durations,supported_frame_images,upscale_factor,creativity,generate_audio,seed,pricing_skus,allowed_passthrough_parameters` |
| `/audio/speech/models` | 39 | 110,878 | `id,name,description,created,input_modalities[],output_modalities[{type:"speech",supported_parameters{voice,response_format,instructions}}],endpoints[{provider_name,provider_slug,input_modalities,output_modalities}]` |
| `/audio/transcriptions/models` | none | 13 | **404.** No dedicated transcription catalog (`/audio/transcription/models` also 404). Use `/models?output_modalities=transcription` (30 rows, endpoint `/api/v1/audio/transcriptions`). |
| `/embeddings/models` (extra) | 40 | 42,937 | Same row shape as `/models`. |
| `/providers` (extra) | 124 | 29,322 | `name,slug,privacy_policy_url,terms_of_service_url,status_page_url,headquarters,datacenters` |

All CONFIRMED live. Counts differ from `/models?output_modalities=all` (image-only 58, speech 43, video 28,
transcription 30) because the dedicated lists use their own rules (e.g. images list 68 includes chat
models that also draw images). Do not mix the two counts.

**Pricing differs by catalog (this matters for a picker):**
- Images: **`/images/models` has no pricing at all.** CONFIRMED. Prices come from either
  `/models?output_modalities=image` (`pricing.image_output`, `image_token`, `prompt`; mostly per token;
  the unit of `image_output` is UNCONFIRMED) or from `GET /images/models/{author}/{slug}/endpoints`, which
  returned `pricing:[{"billable":"output_image","unit":"token","cost_usd":0.00001}, ...]` (live, one model).
- Video: `pricing_skus` is an object of string numbers, and **keys name the unit and vary per model**:
  `duration_seconds`, `duration_seconds_720p`, `duration_seconds_with_audio`, `video_tokens`,
  `cents_per_second_output`, `cents_per_video_output_second_720p`, `cents_per_image_input`, ...
  (50+ distinct keys over 30 models). Example: `google/veo-3.1-fast` `duration_seconds_with_audio: "0.12"`;
  `bytedance/seedance-2.5-flash` `video_tokens: "0.000007"`. Whether `duration_seconds_*` is USD per second
  and `cents_per_*` is in cents follows the key names; the response states no unit. UNCONFIRMED.
  A single price column for video is not possible.
- Speech: the speech catalog rows carry **no pricing**. `/models?output_modalities=speech` rows carry
  `pricing.prompt` (e.g. `"0.00002"` for Seed-TTS 3.0) with an unstated unit (per character or token).
  UNCONFIRMED.
- Rate: `pricing_skus` and `pricing` are both strings. Parse as decimals.

### A3. Maker (author) vs routing provider

- Model maker = id prefix before the first `/` (`google`, `openai`, `anthropic`, `z-ai`, `x-ai`,
  `meta-llama`, `qwen`...). There is no `author` key in any `/models` row (union of keys above). The
  `name` field also starts with a display form of the maker (`"Google: Gemini 4 Neon"`). A `model_authors`
  filter takes the same prefix (live: `model_authors=anthropic` -> 36 rows). CONFIRMED.
- Top makers in the live chat-capable list: openai 62, qwen 39, google 37, mistralai 19, z-ai 17,
  anthropic 16, deepseek 14, nvidia 11. CONFIRMED live.
- Ids can carry a suffix after `:` (`:batch`, `:free`) and an alias prefix `~` (e.g. `~unbiased/pareto-latest`
  has maker `unbiased` after the `~`). Strip `~` before taking the prefix. CONFIRMED live.
- Routing providers (who serves it): `GET /providers` (124 rows, fields above) is a global host list.
  Per model: `GET /models/{author}/{slug}/endpoints` (`links.details` in each row), data has
  `endpoints[]` with `provider_name`, `tag`, `pricing`, `quantization`, `uptime_*`, `supported_parameters`,
  `status`. Live: `google/gemini-4-neon` has 5 endpoint entries (Google AI Studio flex/priority, Google
  Vertex...). The maker "google" and host "Google Vertex" are different things. CONFIRMED live.
- `GET /models/user`, `/models/user/providers` return 401/404: not usable without a key.

### A4. Video input, tools, structured output

- Video input: `"video" in architecture.input_modalities`. Live count in the default list: 103 rows,
  98 text-output; 85 are chat-capable. Server-side: `input_modalities=video`. CONFIRMED.
- Tool calling: `"tools"` in `supported_parameters` (404 of 456 text-output rows; `tool_choice` 406).
- Structured output: `"structured_outputs"` (399 of 456) and `"response_format"` (404). The two
  flags are different: `response_format` = JSON mode at least; `structured_outputs` = JSON-schema mode.
  Which one Pydantic AI needs is not settled here. UNCONFIRMED.
- Reasoning: `"reasoning"` / `"include_reasoning"` / `"reasoning_effort"` in `supported_parameters`
  (also the richer `reasoning` object). Other values seen: `max_tokens, temperature, top_p, top_k, seed, stop,
  frequency_penalty, presence_penalty, repetition_penalty, logprobs, top_logprobs, logit_bias, min_p,
  verbosity, max_completion_tokens, parallel_tool_calls, web_search_options, top_a, prediction`.
- Combination for "agent that can watch a video": chat-capable + video input + tools + structured = 75
  models today. Server query: `input_modalities=video&supported_parameters=tools,structured_outputs&endpoints=/api/v1/chat/completions` -> 67 rows
  (differs from my 75 count; the server filter or my union rule differs; I did not find out why). UNCONFIRMED which is right.
- The flags are per model, not per host. An individual host may drop a parameter (see `/endpoints`
  `supported_parameters`). Whether OpenRouter really accepts a large video for a given Gemini endpoint is
  UNCONFIRMED (carried over from research-providers A4).

### A5. Size, count, caching, limits

- Text-output default list: **475 rows, 923,621 bytes (902 KB)** raw; **86,446 bytes gzip** (about 94%
  smaller; send `Accept-Encoding: gzip`). With `output_modalities=all`: 736 rows, 1,237,839 bytes. CONFIRMED live.
- Of the 475: 456 text-only output, 19 with other output (image 13, audio 4, video 2); 96 are `:batch`;
  10 are `:free`; 379 serve `/api/v1/chat/completions` (360 with text-only output). Free-priced text rows: 11.
- Caching: response headers `cache-control: public, max-age=120, stale-while-revalidate=3600,
  stale-if-error=3600`, `cf-cache-status: HIT`, `last-modified` present, `access-control-allow-origin: *`.
  So the data is edge-cached and changes at most every ~2 minutes; a local cache of an hour is fine.
  The overview page says only "cached at the edge". CONFIRMED live.
- No `x-ratelimit-*` header on these GETs. The limits page (https://openrouter.ai/docs/api/reference/limits)
  lists free-model limits (20/min, 50 or 1000/day), key-management limits, and a Cloudflare DDoS note.
  It does not mention catalog endpoints, so no stated limit exists for them. UNCONFIRMED whether one exists.
- No `?fields=` option; no slim mode. To shrink the payload: filter server side and gzip.

---------------------------------------------------------------------------------------------

## B. Sunra (sunra.ai)

### B1. Model list with categories

`GET https://api.sunra.ai/v1/models` -> **public, no key**. HTTP 200. CONFIRMED live. The docs call it the
no-auth model lister (https://docs.sunra.ai/platform/pricing.md); it has no page of its own in llms.txt.
- Envelope: `{"object":"list","data":[...],"has_more":bool,"url":...}`.
- Paging: default **10 rows**; `?limit=` accepted (100 worked; **10000 returned all 267 in 332,275 bytes,
  `has_more:false`**, gzip 40,684 bytes); `starting_after=<id>` works; `page=` is ignored. CONFIRMED live.
- Rate limit headers on this call: `x-ratelimit-limit: 1800`, `x-ratelimit-reset: 60` (seconds). CONFIRMED live.
- Row fields: `id` (`model_<hex>`), `object`, `name`, `display_name`, `alias` (the `owner/model` string used
  in URLs and canonical ids), `description`, `owner{id,name,icon_url}`, `tags[]`, `modalities[]`,
  `functions[]`, `series`, `endpoints[{display_name,path,name,order,examples}]`, `i18n`, `openapi` (URL of a
  per-model OpenAPI JSON), `metadata{is_llm,featured,show_price_on_homepage,commercial_use}`, `thumbnail_url`.
  CONFIRMED live. (Not every row has `metadata`; guard it.)
- **Categories** (all CONFIRMED live over 267 rows):
  - `tags`: text 65, image 64, video 47, audio 41, 3d 8, music 4, speech 1, dubbing 1, voice 1.
  - `modalities` like `modality-text-video` 47, `modality-image-video` 53, `modality-text-image` 62,
    `modality-image-image` 74, `modality-text-audio` 30, `modality-text-text` 87.
  - `functions` like `function-generate-videos` 53, `function-generate-images` 67, `function-generate-speech` 23,
    `function-image-inpainting` 33, `function-generate-text` 84, `function-transcription` 3.
  - **Endpoint names** are the best match for your five tasks: `text-to-video` (45), `image-to-video` (52),
    `reference-to-video` (23), `text-to-image` (61), `image-editing` (37) plus `image-to-image` (13) and
    `edit` (7), `text-to-speech` (18), `speech-to-text` (4), `chat/completions` (83), `responses` (11),
    `messages` (10). An endpoint path is `{owner}/{model}/{endpoint}`, e.g. `bytedance/seedance-2.5/text-to-video`.
- Owner = maker (`openai` 29, `google` 27, `bytedance` 21, `qwen` 18, `minimax` 18, `kling` 16,
  `elevenlabs` 12, `xai` 11, `anthropic` 10). Same as the alias prefix.
- Docs: canonical ids are provider-independent; legacy provider-specific ids "no longer appear in the public
  catalog"; `GET /v1/models/{owner}/{model}/providers?operation=...` lists hosts
  (https://docs.sunra.ai/multimodal/canonical-model-endpoints.md). CONFIRMED (docs); endpoint not tried.
- Input and output schema per endpoint: the `openapi` URL in each row, or
  `https://platform.sunra.ai/models/{owner}/{model}/{endpoint}/llms.txt` (index
  https://platform.sunra.ai/llms.txt, 520 links; sitemap https://platform.sunra.ai/sitemap.xml, 2354 urls). The LLM endpoint
  page's schema blocks are empty (`{}`), so they give nothing for text models. CONFIRMED live.

### B2. Pricing API

| Call | Key? | Result |
|---|---|---|
| `GET /v1/pricing` | **Key needed** (401 `authorization_header_missing`, says `Authorization: Key <key>`). CONFIRMED live | Docs: list with `display` and `tooltip`; paging `limit` 1-10000 (default 10), `starting_after`, `model_ids` (comma list). CONFIRMED (docs) |
| `GET /v1/pricing/model/{model_id}/endpoint/{endpoint}` | **No key** (200 without header). CONFIRMED live | One "price card" |

`{model_id}` is the `model_...` id from `/v1/models` (not the alias). Live example, seedance-2.5
`text-to-video`:
```json
{"id":"mep_a8667306661f","object":"model_endpoint_price","model":"model_ba3689b67e66",
 "model_endpoint":"text-to-video","model_name":"seedance-2.5",
 "display":"$2.90-$11.70 per M tokens",
 "tooltip":"Without input video: $10.70/M tokens (480p/720p), ... With input video: $6.40/M ...",
 "type":"post_calculated","prices":[{"usage_key":"units","unit_amount":"0.001"}],"freeze_amount":"75"}
```
Fields (docs): `type` is `pre_defined` (fixed at submit) or `post_calculated` (settled after); `prices[]`
rows have `unit_amount` (string, dollars), optional `matches` (exact, `$gt/$gte/$lt/$lte/$in/$nin`,
`$size*`), optional `usage_key` (amount x that request value); first matching row wins; a missing request
parameter never matches; `freeze_amount` is the max reserve. CONFIRMED (docs + live).
Units differ by model: here `unit_amount 0.001` times `units`, so 1000 units = $1, while `display` text is
per M tokens (consistent with research-providers.md). So a numeric price needs the `matches` rules or the
human `display` string. For a picker, `display` is the one stable human string. CONFIRMED live.

**LLM price cards:** the endpoint name contains a slash (`chat/completions`). Two live calls with it
(raw and `%2F`) returned 404 "Cannot GET". So no public price card for LLM endpoints found. UNCONFIRMED
whether `GET /v1/pricing` (with key) returns them. `https://docs.sunra.ai/llm/token-usage.md` documents token
counts only and no price fields in responses.

**Fair public catalogs without a key:** `GET /v1/models` (above), `platform.sunra.ai/llms.txt`,
per-endpoint `llms.txt`, the sitemap, and the per-endpoint price card. Sunra publishes these itself (llms.txt is
linked from its docs). Price for all models without a key: not available (list endpoint needs a key).
CONFIRMED.

### B3. Does Sunra offer text models?

Yes. https://docs.sunra.ai/llm/llm-quickstart.md : base `https://api-llm.sunra.ai`, Bearer key, endpoints
`/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1/embeddings`. Video input is listed only for
Chat Completions ("vision (images, audio, video, files)"). Live `GET https://api-llm.sunra.ai/v1/models`
-> 401 (key needed), so the list of LLM models comes from the multimodal `/v1/models` call instead.
The catalog has 84 rows with `metadata.is_llm`, 83 with a `chat/completions` endpoint, 11 with `responses`.
Examples in the live list: `google/gemini-4-neon`, `google/gemini-4-argon`, `openai/gpt-6.2-sol`,
`openai/gpt-6.2-astra`, `anthropic/claude-sonnet-5-5`, `anthropic/claude-opus-5-5`, `xai/grok-4.7`,
`qwen/qwen4-max`, `deepseek/deepseek-flash`. CONFIRMED live. Which LLMs accept video, tool calling or
structured output: no field says so in the catalog. UNCONFIRMED. Per-token prices: UNCONFIRMED.
Auth scheme (`Key` vs `Bearer`) is still the open item from research-providers.md.

---------------------------------------------------------------------------------------------

## C. OpenAI (api.openai.com)

### C1. `GET /v1/models`

Needs a key (no-key GET returned 401 "Missing bearer authentication"). CONFIRMED live.
Reference https://developers.openai.com/api/reference/resources/models/methods/list :
`{"object":"list","data":[{"id","object":"model","created" (unix s),"owned_by","shutdown_date" (string or null)}]}`.
No pricing, no modality, no capability, no context length. CONFIRMED (docs). `shutdown_date` is new to
me and useful: a picker can hide models near shutdown. The doc example shows one model with
`2026-10-23`.
**Machine-readable pricing or capability API: none.** The pricing page itself says it "does not offer a
pricing API, JSON, or CSV download"; docs are markdown (append `.md` to a docs URL). The per-model docs pages
list modalities and prices as markdown. CONFIRMED (docs). Index: https://developers.openai.com/api/docs/models/all.md .

### C2. Current models and prices (https://developers.openai.com/api/docs/pricing.md, read 2026-11-30)

Standard tier, short context (<=272K tokens), USD per 1M tokens: input / cached input / output.

| id | input | cached | output | in modalities |
|---|---|---|---|---|
| gpt-6.2-astra (top) | 8.00 | 0.40 | 40.00 | text, image |
| gpt-6.2-sol (flagship, "go-to") | 2.00 | 0.10 | 10.00 | text, image |
| gpt-6.1-terra | 1.00 | 0.05 | 5.00 | text, image |
| gpt-6-luna (cheap) | 0.10 | 0.01 | 0.50 | text, image |
| gpt-6-sol | 2.00 | 0.20 | 10.00 | text, image |
| gpt-6-astra | 10.00 | 1.00 | 50.00 | text, image |
| gpt-5.4-mini | 0.75 | 0.075 | 4.50 | text, image |
| gpt-5-nano | 0.05 | 0.005 | 0.40 | text, image |
| gpt-4o-mini | 0.15 | 0.075 | 0.60 | text, image |

Over 272K prompt tokens the GPT-6 rates rise (gpt-6.2-sol: $4 in / $15 out in the OpenRouter list).
GPT-6.x have 1,050,000 context, 128,000 max output, reasoning always on (the API rejects effort `none`
for gpt-6.2-sol/astra per the model pages). Cheap tier is `gpt-6-luna`; the table has many older ids
(gpt-5.x, 4.1, o3). CONFIRMED (docs).

**Image generation** (per 1M tokens, image in / cached / image out; text in / cached):
`gpt-image-2.6-sunburst` and `-flare`: 8 / 2 / **30**; text 5 / 1.25. Same for `gpt-image-2.5-sunburst|flare`
and `gpt-image-2`. `gpt-image-1.5`: 8 / 2 / 32. `gpt-image-1-mini`: 2.50 / 0.25 / 8. Batch halves it
(2.6: 4 / 15). There is no per-image price on the page; cost = tokens x rate. CONFIRMED (docs).

**TTS:** `tts-1` $15 per 1M characters; `tts-1-hd` $30 per 1M characters; `gpt-4o-mini-tts` $0.60 text in
and $12 audio out per 1M tokens. Re-check result: **CONFIRMED again** on
https://developers.openai.com/api/docs/deprecations.md : all three plus `gpt-4o-mini-tts-2025-03-20` and
`-2025-12-15` are "Deprecated", shutdown 2027-01-06, named replacement `gpt-realtime-2.1-mini`. The
https://developers.openai.com/api/docs/guides/text-to-speech.md banner says `gpt-realtime-2.1-mini` "isn't
a supported model for `/v1/audio/speech`", and the speech reference enum
(https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create.md) still lists only the
four old ids. So **no TTS model exists on `/v1/audio/speech` after 2027-01-06.** CONFIRMED.

**Other ways to get speech (all different workflows):**
1. **Chat Completions + `gpt-audio-1.5`** (https://developers.openai.com/api/docs/guides/audio-chat-completions.md ,
   model page https://developers.openai.com/api/docs/models/gpt-audio-1.5.md): `POST /v1/chat/completions`,
   `modalities:["text","audio"]`, `audio:{"voice":"alloy","format":"wav"}`; response
   `choices[0].message.audio.data` = base64 WAV, plus `.transcript`. Non-streaming, one call, whole file. CONFIRMED
   (docs example writes `dog.wav` from that field). Price: text $2.50 in / $10 out; audio $32 in / **$64 out** per 1M tokens.
   128K context, 16,384 max output tokens. Endpoint support: Chat Completions only; Responses, Realtime,
   `/audio/speech` not supported. The older `gpt-audio`, `gpt-audio-mini`, `gpt-4o-audio` shut down 2027-01-20
   with `gpt-audio-1.5` as replacement, so `gpt-audio-1.5` is the one that stays. CONFIRMED. Format list beyond
   `wav`, whether it speaks an exact script word for word, and sample rate: UNCONFIRMED. The docs describe it as a
   conversational model, not a reader.
2. **Realtime API** (`gpt-realtime-2.1-mini`, `gpt-realtime-2.1`): WebSocket / WebRTC / SIP event streams with
   base64 PCM chunks (`audio/pcm`, rate 24000 in the docs' session example). Audio comes as a stream of
   events; there is no single non-streaming file response. Prices (per 1M tokens, audio in / cached / out):
   `gpt-realtime-2.1-mini` 10 / 0.30 / 20; `gpt-realtime-2.1` 32 / 0.40 / 64. CONFIRMED (docs). Route support:
   `v1/realtime` only (model page). Max session 60 minutes.
3. Responses API: `gpt-audio-1.5` says Responses "Not supported"; the audio guide says the Responses docs describe
   text and image inputs with text output. No audio output via Responses. CONFIRMED (docs).
4. GPT-Live (`gpt-live-1.1`, `gpt-live-1`, $0.05/min active) is a session API; not a one-shot call. CONFIRMED (docs).

### C3. Video input to OpenAI text models

**None.** Every current text-model page read lists text and image in only (gpt-6.2-sol, 6.2-astra, 6.1-terra,
6-luna, 6-sol, 6-astra, 5.6-*, 5.5, 5.4, 5.4-mini/nano, 5-mini/nano, 4.1, 4o, 4o-mini, chat-latest, o3);
`gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6.1-terra` say "Unsupported modalities: audio, video".
https://developers.openai.com/api/docs/guides/file-inputs.md : the Responses API takes `input_file` for pdf, text,
code, documents, presentations, spreadsheets; Chat Completions takes only PDF as `file`. Limits: each file under 50 MB,
combined 50 MB per request. **No video file type or MIME (no mp4) in the accepted list**, and no `input_video`
part exists. The standard way is to send frames as images (the images guide, size not read). CONFIRMED (docs).
`gpt-realtime-2.1*` take text, audio, image; `gpt-live-1.1` takes audio, text. None take video. CONFIRMED.
Consequence: with the real OpenAI, a "watch the video" agent must be a different provider (Google, or an
OpenRouter / Sunra model with video input).

### C4. Pydantic AI 2.71 source (read in `.venv/lib/python3.13/site-packages/pydantic_ai`)

Version: `pydantic_ai_slim-2.71.0.dist-info`. OpenAI code is under `models/openai/` (`_chat_model.py`, `_responses_model.py`).

**Which class for real OpenAI:** `OpenAIResponsesModel`. In `models/__init__.py` (`infer_model`) the string
prefix `openai:` builds `OpenAIResponsesModel`; `openai-chat:` builds `OpenAIChatModel`. `providers/openai.py`
profile comment: GPT-6 "rejects function tools on Chat Completions while reasoning is on, asking for
`/v1/responses` or `reasoning_effort='none'` (verified live on gpt-6-luna, gpt-6-sol, gpt-6.1-terra, gpt-6-astra,
gpt-6.1-sol, gpt-6.2-sol and gpt-6.2-astra, 2026-11)"; `OpenAIChatModel` raises `ModelRequestRejectedError` before
sending. Models that always reason (gpt-6.1-sol, 6.2-sol, 6.2-astra, 6-astra) pin efforts `low..max` in
`profiles/openai.py`. CONFIRMED (source).

**`thinking` mapping:** same helper `resolve_openai_thinking_effort` (`models/openai/_reasoning.py`) for both.
Base map `OPENAI_REASONING_EFFORT_MAP` (`profiles/openai.py`): `True`->medium, `False`->none, `minimal`, `low`,
`medium`, `high`, `xhigh` -> same, **`max`->`xhigh`**. If the model's profile pins `openai_reasoning_efforts`, the
closest accepted effort at or above the request is chosen (False -> the model's lowest, since it cannot be
turned off). `max` is sent as `max` only if the profile flag says so:
- Responses (`_translate_thinking`, `_responses_model.py` ~2121): sends `reasoning: {effort: ...}`; `max` allowed when
  `openai_responses_supports_max_reasoning_effort` (set in `providers/openai.py`, tied to prompt-cache-breakpoint
  support). Explicit `openai_reasoning_effort` setting wins over `thinking`. Also `openai_reasoning_summary`,
  `openai_reasoning_mode`, `openai_reasoning_context` settings exist.
- Chat (`_translate_thinking`, `_chat_model.py` ~452): sends top-level `reasoning_effort`; `max` allowed only if
  `openai_chat_supports_max_reasoning_effort` (the code comment: OpenAI's own Chat Completions rejects `max`
  on every model, so it falls back to `xhigh`).
CONFIRMED (source). Sampling params (temperature etc.) are dropped when reasoning is active (`drop_sampling_params_for_reasoning`).

**Video `BinaryContent`: refused, not sent, by both classes.**
- `OpenAIResponsesModel`: `binary_content_to_response_content` raises `NotImplementedError('BinaryContent with video is
  not supported in OpenAI Responses ...')`; `VideoUrl` raises the same style error; class attr
  `_unsupported_file_inputs = {'audio','video'}` turns off `supports_video_input` in the profile.
- `OpenAIChatModel`: `_map_binary_content_item` raises `NotImplementedError('VideoUrl is not supported in OpenAI Chat
  Completions user prompts')`; `_unsupported_file_inputs = {'video'}`. Chat does send audio (`input_audio`, WAV or MP3) and PDFs.
- In a user prompt, a video the profile cannot read still fails the request (`_file_input.py`; tool-return files are
  replaced by a note instead). So the error is raised at request build, before any network call. CONFIRMED (source).
- For contrast, `OpenRouterModel` (`models/openrouter.py`) has `_unsupported_file_inputs = frozenset()` and sends video
  (already noted in research-providers.md A4); OpenRouter's profile sets `supports_video_input=False` for some model
  families (`providers/openrouter.py` line ~378; which families: not read). UNCONFIRMED.

**Cost / usage:** `map_usage` (`models/openai/_response_fields.py`) builds `RequestUsage` from the response's
`usage` (input, output, cached, reasoning tokens in `details`). **OpenAI sends no cost field, so cost is computed**:
`ModelResponse.cost()` (`messages.py`) calls `genai-prices` with model name, provider name and `provider_url`.
Installed `genai-prices` 0.2.5 (checked by calling its `calc_price` offline) priced `gpt-6.2-sol` at 1000 in +
1000 out tokens = $0.012 (matches $2 / $10) and `gpt-6-luna` = $0.0006. For a custom base_url
(`http://localhost:11434/v1`, model `llama3`) and for OpenRouter-style ids (`openai/gpt-6.2-sol` with
provider `openai`) it raised `LookupError: Unable to find model`. So: cost for real OpenAI works for known ids and
fails (raises) for unknown or local ones; usage tokens are always present. If the response omits usage,
`usage.unmeasured_requests` is non-zero and `cost()` raises ValueError. CONFIRMED (source + offline call).
OpenRouter differs: its cost is in `provider_details["cost"]` (research-providers.md).

**Custom base_url (OpenAI-compatible servers): which class is safer?**
- Use **`OpenAIChatModel` with `OpenAICompatibleProvider(name, base_url=..., api_key=...)`**
  (`providers/openai_compatible.py`). Its docstring: use it for any service "that doesn't have a provider of its
  own", with Chat, "or with `OpenAIResponsesModel` if the service implements the Responses API".
- `OpenAIProvider(base_url=...)` is documented as for "OpenAI itself, or a transparent proxy to it". Changing its
  `base_url` does NOT change the OpenAI model profile or `canonical_system`, so OpenAI-only flags stay on
  (e.g. `openai_chat_function_tools_require_reasoning_off` for GPT-6 names; `openai_chat_supports_allowed_tools=True`
  "Set here rather than in `openai_model_profile` because OpenAI-compatible Chat Completions APIs don't all honor it:
  OpenRouter and xAI silently ignore it"), and OpenAI-encrypted reasoning could be replayed to a non-OpenAI server.
  The compatible provider builds the profile without those flags (`_vendor_prefixed_model_profile`) and keys history by
  its own name. CONFIRMED (source docstrings).
- Chat Completions is the lowest common denominator: servers differ on `/v1/responses` (see D1). The user's
  `OPENAI_BASE_URL` setting is read by `OpenAIProvider` if `base_url` is None (`providers/openai.py` ~224);
  `OpenAICompatibleProvider` takes an explicit `base_url`. CONFIRMED (source).
- The class choice for a user-supplied server is a design decision outside this research. I only state what the
  source says.

---------------------------------------------------------------------------------------------

## D. OpenAI-compatible servers

### D1. `GET {base_url}/models`

- Yes, it is the common listing call. Shape for all: `{"object":"list","data":[{"id","object":"model","created","owned_by"}]}`.
  No pricing, no modalities, no context length in the documented shape. (Servers may add extra keys.)
- **LiteLLM proxy** (https://docs.litellm.ai/docs/proxy/model_discovery): `GET /v1/models`, Bearer key; the list
  is filtered by the key's access; rows `id, object:"model", created, owned_by`. CONFIRMED (docs). LiteLLM also has
  `GET /model/info` (same filtering; "mapped cost and context data" per
  https://docs.litellm.ai/docs/proxy/model_management). Exact field names for cost or capabilities were not shown in
  the docs read. UNCONFIRMED. A picker could not rely on it for other servers anyway.
- **Ollama** (https://docs.ollama.com/api/openai-compatibility): `/v1/models` and `/v1/models/{model}` supported;
  documented fields are `created` (last modified) and `owned_by` (username, default `library`). Also supports
  `/v1/chat/completions` (vision as base64 `image_url` data only; image URLs not supported; no video mention) and
  a stateless `/v1/responses`. CONFIRMED (docs).
- **LM Studio** (https://lmstudio.ai/docs/developer/openai-compat): `GET /v1/models`, `/v1/responses`,
  `/v1/chat/completions` (text and images), `/v1/completions`, `/v1/embeddings`. CONFIRMED (docs). Response fields not shown.
- **vLLM** (https://docs.vllm.ai/en/latest/serving/online_serving/): `/v1/models` listed ("List available models"),
  plus `/v1/chat/completions`, `/v1/responses`, `/v1/completions`, `/v1/audio/transcriptions`. CONFIRMED (docs).
  Extra fields such as `max_model_len` in rows: UNCONFIRMED (not in the docs read).
- Pricing for local servers: none (they are free to call). Expect `id` only; token cost is the user's own and the
  `genai-prices` lookup fails (section C4), so the app would need its own cost handling for these. UNCONFIRMED in practice (no server was run).
- OpenRouter's `/models` is the exception in this group: it is the only one here with pricing and modalities.

---------------------------------------------------------------------------------------------

## What this means for picker design (facts only)

- Three very different catalog shapes: OpenRouter (rich, public, filterable), Sunra (public list with
  categories by endpoint name; text-model data thin), OpenAI and compatible servers (ids only, key needed).
- OpenRouter: text list is 902 KB raw, 86 KB gzip; edge cache of 2 minutes; filter `:batch` and `:free` rows;
  group by id prefix; take video input, tools and structured output from `architecture.input_modalities` and
  `supported_parameters`; prices are per-token strings.
- Image, video, speech prices on OpenRouter are not in one shape (see A2); video prices differ by key name.
- Sunra prices are per-endpoint cards with rules; list pricing needs a key; LLM price cards were not found public.
- OpenAI needs a hand-kept table or the markdown docs for prices and modalities; none handles video input.

## Open gaps (all UNCONFIRMED)

- Whether OpenRouter keeps `/models` public (docs say key required).
- Unit of OpenRouter `pricing.image_output` and speech `pricing.prompt`; whether `cents_per_*` video keys are cents.
- Why the server-side video+tools+structured filter returned 67 rows when my local count was 75.
- `gpt-audio-1.5` reading a script verbatim; formats other than wav; sample rate.
- Sunra LLM prices and capability flags; `GET /v1/pricing` shape for LLMs; Sunra `Key` vs `Bearer`.
- LiteLLM `/model/info` field names; vLLM row extras; behaviour of any local server (none was run).
- Which OpenRouter model families Pydantic AI marks `supports_video_input=False` (providers/openrouter.py).
