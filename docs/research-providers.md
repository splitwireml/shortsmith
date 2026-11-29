# Provider research: OpenRouter, Sunra, OpenAI (video / image / TTS)

Date: 2026-11-26. Sources: official docs and the providers' own public machine-readable
endpoints, read on this date. No paid or authenticated calls were made. Anything not
confirmed is marked **UNCONFIRMED**. Model catalogs change weekly; ids below are examples
seen on that date, not guarantees. Targeted updates below were researched 2026-11-28;
the only additional API requests were public catalogs and one unauthenticated Sunra status GET.

## Headline facts

- **OpenAI Videos API (Sora) is gone.** Shut down 2026-09-24, "no one-to-one replacement"
  (https://developers.openai.com/api/docs/deprecations). The endpoint page is kept "for reference only"
  (https://developers.openai.com/api/reference/resources/videos/methods/create). So provider C has **no video**.
- **OpenAI TTS is being retired.** `tts-1`, `tts-1-hd`, `gpt-4o-mini-tts` shut down 2027-01-06; the named
  replacement `gpt-realtime-2.1-mini` is **not** supported on `/v1/audio/speech`
  (https://developers.openai.com/api/docs/guides/text-to-speech). Still works today.
- `gpt-image-1` was shut down 2026-10-23; use `gpt-image-2.5-sunburst`/`-flare` (or 2.6) (deprecations page above).
- OpenRouter now has real endpoints for all three kinds: `/images`, `/videos` (async), `/audio/speech`.
- Sunra is async-queue only; every model has its own input/output schema (no shared shape).

---------------------------------------------------------------------------------------------

## A. OpenRouter

Base URL `https://openrouter.ai/api/v1`. Auth `Authorization: Bearer $OPENROUTER_API_KEY`,
`Content-Type: application/json`. Docs: https://openrouter.ai/docs/features/multimodal/image-generation ,
https://openrouter.ai/docs/features/multimodal/video-generation ,
https://openrouter.ai/docs/features/multimodal/text-to-speech ,
https://openrouter.ai/docs/features/multimodal/audio .
Public catalogs (no key needed, fetched today): `GET /videos/models`, `GET /images/models`,
`GET /audio/speech/models` (e.g. https://openrouter.ai/api/v1/videos/models).

### A1. Video (async)

| Item | Value |
|---|---|
| Submit | `POST /videos` -> 202 `{id, polling_url, status:"pending"}` |
| Poll | `GET {polling_url}` (same `VideoGenerationResponse` shape) |
| Download | `GET /videos/{jobId}/content?index=0` (with Bearer) via `unsigned_urls[]`; or `urls[]` = signed, no key needed, until `expires_at` (treat as secret) |
| Statuses | non-terminal `pending`, `in_progress` (+ optional `status_detail`: `submitting`,`queued_at_provider`,`generating`,`finalizing`; optional `progress` 0-100). Terminal: `completed`, `failed`, `cancelled`, `expired` (`error` is a string). Content before `completed` -> 404; after `expires_at` may be 410/5xx |
| Cost | completed poll body has `usage: {cost (USD), is_byok}`; webhook has same. Per-unit prices in `GET /videos/models` -> `pricing_skus` |
| Webhook (optional) | `callback_url` (HTTPS) -> `video.generation.*` events, `X-OpenRouter-Signature` HMAC |

Request fields: `model`, `prompt`, `duration` (int s; `-1` = provider decides on some models), `resolution`
(`480p`..`4K`), `aspect_ratio` (`9:16` etc.) or `size` (`WxH`), `generate_audio` (bool), `seed`,
`frame_images[]` = `{"type":"image_url","image_url":{"url":...},"frame_type":"first_frame"|"last_frame"}`,
`input_references[]` (same entry shape; style/content refs), `provider{only,order,ignore,options}`,
`callback_url`, `previous_job_id`. If both `frame_images` and `input_references` are sent, `frame_images` wins.
**Frame image URL (2026-11-28):** OpenRouter's official video skill explicitly permits a public HTTPS
URL or an inline data URL such as `data:image/png;base64,...` for `frame_images[].image_url.url`
(https://github.com/OpenRouterTeam/skills/blob/83827c3f3b1200bc3b609f4ab4ec3241c0cfb7ad/skills/openrouter-video/SKILL.md#parameters).
This is documented support, not an observed generation: successful data-URL processing through each routed
provider remains **UNCONFIRMED** without a live job.

Minimal body (doc's own example, adapted to vertical):
```json
{"model":"google/veo-3.1","prompt":"...","duration":8,"resolution":"720p","aspect_ratio":"9:16",
 "generate_audio":true,
 "frame_images":[{"type":"image_url","image_url":{"url":"https://..."},"frame_type":"first_frame"},
                 {"type":"image_url","image_url":{"url":"https://..."},"frame_type":"last_frame"}]}
```

Per-model capabilities (from `GET /videos/models`, 2026-11-26; per-model, check `supported_*` at runtime):

| Model id | Durations (s) | 9:16 | first / last frame | Price (pricing_skus, USD) |
|---|---|---|---|---|
| `google/veo-3.1` | 4,6,8 | yes | yes / yes | $0.40/s with audio, $0.20/s no audio (720p/1080p) |
| `google/veo-3.1-fast` | 4,6,8 | yes | yes / yes | $0.10/s 720p audio ($0.12 other) |
| `google/veo-3.1-lite` | 4,6,8 | yes | yes / yes | $0.05/s 720p audio |
| `google/gemini-omni-1.2-flash` | 3..15 | yes | yes / yes | ~$0.0695/s 720p with audio |
| `bytedance/seedance-2.0` / `-fast` | 4..15 | yes | yes / yes | per video token (`video_tokens`) |
| `bytedance/seedance-2.5` | -1, 4..30 | yes | yes / yes | per video token |
| `alibaba/wan-3.0` | 2..30 | yes | yes / yes | $0.05-0.20/s by resolution |
| `x-ai/grok-imagine-video-1.5` | 1..15 | yes | yes / yes | n/a here |

**All catalog frame positions, 2026-11-28:** the public
https://openrouter.ai/api/v1/videos/models returned 30 models. Its `supported_frame_images` advertises:

- Both positions (16): `alibaba/wan-3.0`, `alibaba/wan-3.0-prime`, `black-forest-labs/flux-3-video`,
  `bytedance/seedance-2.0`, `bytedance/seedance-2.0-fast`, `bytedance/seedance-2.0-mini`,
  `bytedance/seedance-2.5`, `bytedance/seedance-2.5-flash`, `google/gemini-omni-1.1-flash`,
  `google/gemini-omni-1.2-flash`, `google/veo-3.1`, `google/veo-3.1-fast`, `google/veo-3.1-lite`,
  `minimax/hailuo-3`, `minimax/hailuo-3-max`, `x-ai/grok-imagine-video-1.5`.
- First only (8): `alibaba/happyhorse-1.0`, `alibaba/happyhorse-1.1`, `heygen/heygen-video-1`,
  `minimax/hailuo-2.3`, `runway/gen-4.5`, `tbc/mischief-1`, `x-ai/grok-imagine-video`,
  `x-ai/grok-imagine-video-1.5-lite`.
- No frame positions advertised (`null`, 6): `black-forest-labs/flux-video-edit`,
  `black-forest-labs/flux-video-upscale`, `heygen/avatar-iv`, `heygen/heygen-avatar-6`,
  `heygen/heygen-avatar-6-turbo`, `runway/aleph-2`. None advertised last-frame-only.

These are advertised positions, not a live test of each combination; `null` is not proof of rejection.
The catalog describes one selected serving endpoint per model; explicit routing can change its constraints
(https://openrouter.ai/docs/guides/overview/multimodal/video-generation#model-discovery).

Multi-reference images for video: `input_references` exists in the API, but `GET /videos/models` has
**no per-model field** saying which models accept it or how many (UNCONFIRMED per model; docs say
"reference-to-video"). Frame images are the documented path. In the 2026-11-28 catalog, Omni, Wan 3.0 and
Grok 1.5 advertise every duration from 3 to 15 seconds; both Seedance 2.0 variants and 2.5 start at 4 seconds,
while Veo is 4/6/8 only (https://openrouter.ai/api/v1/videos/models).
Video is not Zero-Data-Retention eligible; failed submissions are not retried on another provider.

### A2. Image

Two routes.

**(i) `POST /images`** (documented, preferred): body `model`, `prompt`, `aspect_ratio` (enum incl. `9:16`),
`resolution` (`512,768,1K,1.5K,2K,4K,8K`) or `size` shorthand, `n` (1-10), `quality`, `output_format`,
`background`, `response_format` (`b64_json` default | `url`), `seed`, `input_references[]`
(`{"type":"image_url","image_url":{"url":"https://... or data:image/...;base64,..."}}`, global max 16, per-model
max in catalog). Reference: https://openrouter.ai/docs/api/api-reference/images/generate-an-image.md
Response: `{created, data:[{b64_json | url, media_type}], expires_at (url mode, 24 h), usage:{prompt_tokens,
completion_tokens,total_tokens, cost (USD, optional), is_byok,...}}`. Failed/cancelled -> not billed, HTTP 502.
Errors: 402 (`limit_source` = `openrouter_in_flight_budget` retry after `Retry-After`; `openrouter_credits`),
403 `openrouter_key_limit`.
Catalog (`GET /images/models`): `google/gemini-3.1-flash-image` (9:16 yes, refs 0-14, n=1, $0.000066/output
token on Vertex), `google/gemini-3-pro-image`, `google/gemini-nano-banana-2.1` (refs 14),
`openai/gpt-image-2.6-sunburst`/`-flare`, `openai/gpt-image-2.5-*` (refs 16), `bytedance-seed/seedream-5-0-pro`,
`black-forest-labs/flux-3-image` (refs 10). Pricing per model at `/images/models/{id}/endpoints`.

**(ii) `POST /chat/completions`** with `modalities` (`"text"|"image"|"audio"`) and free-form `image_config`
(e.g. `aspect_ratio`, `quality`; keys vary per model). Response `choices[0].message.images[]` =
`{"image_url":{"url":"data:image/png;base64,..."}}` (URL or base64), `usage.cost` (double or null)
(https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request.md , schema `ChatAssistantImages`).
Docs say image-only models (Flux etc.) must use `/images`, not chat. Input images in chat use standard
`image_url` content parts (https://openrouter.ai/docs/guides/overview/multimodal/image-understanding).
The exact `image_config` JSON placement in a chat request: **UNCONFIRMED** (page was truncated; the schema says
"object, provider-specific"). Recommendation from facts: `/images` is the cleaner documented shape.

### A3. TTS

`POST /audio/speech` (https://openrouter.ai/docs/features/multimodal/text-to-speech). Body: `model`, `input`
(string, or turns list for multi-speaker), `voice` (model-specific), `instructions`, `response_format`
(`mp3` | `pcm` (default) | `wav`), `speed`, `output_delivery` (`stream` default | `url`), `input_references`
(voice cloning), `provider`. **Response is raw audio bytes** by default (`Content-Type: audio/wav` etc., header
`X-Generation-Id`); with `output_delivery:"url"` -> JSON `{url, expires_at, media_type}` (24 h). `wav` is
**Gemini TTS only**; Gemini TTS rejects `mp3` (400). Gemini TTS on OpenRouter (from `GET /audio/speech/models`):
`google/gemini-3.8-flash-tts`, `google/gemini-3.8-flash-lite-tts`, `google/gemini-2.5-flash-tts`; `response_format` in
`pcm, wav`; 30 voices (Zephyr, Puck, Kore, ...).
Cost: **no usage/cost header or body documented** for speech; pricing is per input character (some per audio
second) in the models catalog. After-the-fact cost via generation id lookup: UNCONFIRMED.
Sample rate / bit depth of OpenRouter `pcm`/`wav`: UNCONFIRMED (Sunra says Gemini 3.8 outputs 24 kHz WAV).
Chat route: `modalities:["text","audio"]`, `audio:{voice,format}`, **stream required**, only `pcm16`; chunks
`choices[0].delta.audio.{data (base64), transcript}` (https://openrouter.ai/docs/features/multimodal/audio).
Non-streaming chat message audio object: `{data (b64), id, expires_at, transcript}`. Use `/audio/speech` for WAV.

### A4. Text agents through chat (researched 2026-11-30, for docs/14)

- Gemini text models on OpenRouter: `google/gemini-4-hydrogen` (listed $1.50 / $7.50 per 1M, same as
  Google) and `google/gemini-4-argon` (https://openrouter.ai/google/gemini-4-hydrogen ,
  https://openrouter.ai/google/gemini-4-argon). `:batch` variants exist; we do not use them.
- Video input: `POST /chat/completions` with a `video_url` content part, a URL or a base64 data URL
  (https://openrouter.ai/docs/guides/overview/multimodal/videos). No OpenRouter-wide size limit is
  stated; limits are per model and provider. **UNCONFIRMED** how big an inline video Gemini through
  OpenRouter takes.
- Cost: every chat answer carries `usage.cost` (credits; one credit is one US dollar) and
  `usage.cost_details`; `usage:{include:true}` is no longer needed
  (https://openrouter.ai/docs/cookbook/administration/usage-accounting).
- Pydantic AI 2.71 (installed) has `OpenRouterModel` + `OpenRouterProvider`; they need the `openai`
  package (extra `pydantic-ai-slim[openrouter]`). Read in its source, `models/openrouter.py`: a video
  `BinaryContent` goes out as a `video_url` data URL; `usage.cost` lands in each response's
  `provider_details["cost"]`; the shared `thinking` model setting becomes OpenRouter's
  `reasoning.effort`.

---------------------------------------------------------------------------------------------

## B. Sunra AI

Docs: https://docs.sunra.ai/llms.txt (index), https://docs.sunra.ai/multimodal/queue.md ,
https://docs.sunra.ai/platform/authentication.md , https://docs.sunra.ai/platform/errors.md ,
https://docs.sunra.ai/platform/file-upload.md , https://docs.sunra.ai/platform/pricing.md .

| Item | Value |
|---|---|
| Base URL | `https://api.sunra.ai/v1/queue` (multimodal). LLM host differs (`api-llm.sunra.ai`, Bearer) |
| Auth | 2026-11-28: [docs](https://docs.sunra.ai/platform/authentication.md) and the [JS client](https://github.com/sunra-ai/sunra-clients/blob/729c5bcd0d16ed34ad97e308d088d43f916026e9/clients/javascript/src/request.ts#L41) use `Authorization: Key <key>`; the [Python client](https://github.com/sunra-ai/sunra-clients/blob/729c5bcd0d16ed34ad97e308d088d43f916026e9/clients/python/src/sunra_client/client.py#L629-L643) sends `Bearer <key>`. One no-key GET of `/v1/queue/requests/00000000-0000-0000-0000-000000000000/status` returned 401 `authorization_header_missing`, directing callers to `Key`. Whether either or both schemes authenticate a valid key is **UNCONFIRMED**; no key was sent. |
| Submit | `POST /v1/queue/{owner}/{model}/{endpoint}` JSON body = model inputs (optional `?webhook=<urlencoded>`; client adds `?logs=1`) -> `{request_id, response_url, status_url, cancel_url}` |
| Status | `GET /v1/queue/requests/{id}/status` -> `status`: `IN_QUEUE` (`queue_position`), `IN_PROGRESS`, `COMPLETED` (with `success: bool`, `error: obj|null`). Cancelled shows as `CANCELED` on the SSE stream (`/status/stream`). The [queue docs](https://docs.sunra.ai/multimodal/queue.md) and [Python parser](https://github.com/sunra-ai/sunra-clients/blob/729c5bcd0d16ed34ad97e308d088d43f916026e9/clients/python/src/sunra_client/client.py#L335-L346) agree on the three polling states (2026-11-28); actual response bodies remain unobserved. |
| Result | `GET /v1/queue/requests/{id}` -> the model output JSON itself (the [Python client](https://github.com/sunra-ai/sunra-clients/blob/729c5bcd0d16ed34ad97e308d088d43f916026e9/clients/python/src/sunra_client/client.py#L494-L498) returns `response.json()`; 2026-11-28). Failed -> HTTP 400 `error.code:"PREDICTION_FAILED"`, `error.details` = prediction error |
| Cancel | `PUT /v1/queue/requests/{id}/cancel` (only while queued) |
| Failure object | `{code, reason?, retryable, message, timestamp?}`; codes `invalid_input`,`unsafe_content`,`service_provider_error`,`internal_server_error`,`task_timeout`. Failed jobs are not charged |
| Other errors | `{"error":{"type","code","message"}}`; 401 auth, 412 `INSUFFICIENT_CREDIT`, 413 `payload_too_large` (JSON body limit 100 KiB), 429 (`x-ratelimit-*`; submit 10 req/s), 524 edge timeout |
| Output files | 2026-11-28: the [Seedance 2.5 output schema](https://platform.sunra.ai/models/bytedance/seedance-2.5/image-to-video/llms.txt) requires `video:{url,content_type,file_name,file_size}` (`SunraFile`); a [Seedance 2.0 example](https://platform.sunra.ai/models/bytedance/seedance-2.0/text-to-video/api) uses `assets-cdn2.sunra.ai`. These are documented/example shapes, not observed live. Output URL lifetime and whether all output URLs need no auth are **UNCONFIRMED**. The one-hour `upload_url` expiry in the [upload docs](https://docs.sunra.ai/platform/file-upload.md) is for the presigned PUT, not an output-file TTL. |
| Input files | pass public URLs. Upload: `POST /v1/storage/upload/initiate {file_name, content_type}` -> `{upload_url (presigned PUT, 1 h), file_url}`; then `PUT` bytes to `upload_url` with matching `Content-Type` (no key). Inline base64 data URIs only where the schema allows, total < ~75 KiB. The Python client auto-uploads `data:` URIs; raw HTTP must do it itself |
| Cost | model output often includes `units` (see below); webhook success payload has `billing:{status,usage,unit_amount,amount,currency}`; `GET /v1/pricing` and `/v1/pricing/model/{id}/endpoint/{endpoint}` (auth required) give price rules; billing dashboard. Failed = free |
| Python client | `pip install sunra-client` (`import sunra_client`; `subscribe`, `submit`, `status`, `result`, `upload`). Uses httpx internally. Raw HTTP is simple (3 calls + upload) |
| Model discovery | `GET https://api.sunra.ai/v1/models` works **without a key** (paginated, `has_more`); per-model schema: `https://platform.sunra.ai/models/{owner}/{model}/{endpoint}/llms.txt` (contains input + output JSON schema); index https://platform.sunra.ai/llms.txt |

`units` semantics are **inconsistent between models**: Gemini Omni and GPT Image say 1 unit = USD 1;
Seedance 2.5 says "1000 units = $1" (model pages below). Treat per model.

### B1. Video (schemas read from the per-model pages, 2026-11-26)

`google/gemini-omni-1.2-flash/image-to-video`
(https://platform.sunra.ai/models/google/gemini-omni-1.2-flash/image-to-video/llms.txt):
input `prompt` (req, <=20000), `image` (req, first frame, URL string), `last_image` (optional; **limits duration to
10 s**), `aspect_ratio` (`16:9`|`9:16`), `duration` int 3..15 (default 10), `resolution` (`360p,720p,1080p,4k`).
Output `{video:{url,content_type,file_name,file_size}, output_video_dur, units (USD), usage}`.
`.../reference-to-video`: `prompt` (req), `image_urls[]` (**max 6** reference images), `video_urls[]` (max 3,
<=3 s each), `aspect_ratio`, `duration` 3..15, `resolution`. Start/end frame and references are separate
endpoints here (no combining).

`bytedance/seedance-2.5/image-to-video`
(https://platform.sunra.ai/models/bytedance/seedance-2.5/image-to-video/llms.txt): `start_image` (req), `end_image`
(optional), `prompt`, `duration` -1 or 4..30, `generate_audio`, `resolution` (`480p..4k`), `output_format`
(`mp4`|`mov`), `draft`. **No aspect_ratio field: ratio follows the first-frame image** (so a 9:16 start image is
required). Output `{video, fps, seed, duration, ratio, resolution, total_tokens, units}`.
`.../reference-to-video`: `reference_images[]` (0-30), `reference_videos[]`, `reference_audios[]`, `ratio`
(`9:16` ok, default `adaptive`), `duration` -1|4..30, `resolution`. Prompt refers to `@Image1`, `@Image2`.

Canonical-endpoint note: https://docs.sunra.ai/multimodal/canonical-model-endpoints.md says use provider-independent
`{owner}/{model}/{operation}` URLs. Veo 3.1 appears in Sunra's marketing text
(https://sunra.ai/llms.txt) but I did not read its schema: UNCONFIRMED. Older doc examples use different field
names (`start_image`, `duration` 5|10 on Kling v2) -- names are model-specific, always read the schema.

### B2. Image with references (editing endpoints)

`google/gemini-nano-banana-2.1/image-editing`: `prompt`, `images[]` (1..14 URLs), `aspect_ratio` (incl. `9:16`),
`resolution` (`1K,2K,4K`), `thinking_level`. Output `{images:[{url,content_type,file_name,file_size}]}`.
`openai/gpt-image-2.6-sunburst/image-editing`: `prompt`, `images[]` (1..16), `width`,`height` (ints, no
aspect enum), `n` 1-4, `quality`, `output_format`, `mask`, `markup`. Output `{images[], units (USD at parity)}`.
Text-to-image counterparts exist (`.../text-to-image`), e.g. `black-forest-labs/flux-kontext-max/text-to-image`
takes `aspect_ratio` (https://docs.sunra.ai/multimodal/text-to-image.md). Generation with refs = use `image-editing`.

### B3. TTS

`google/gemini-3.8-flash-tts/text-to-speech`: `text` (req), `voice` (30 Gemini voices, default `Kore`), `style`.
Output `{audio:{url,content_type,file_name,file_size}, usage (Google token usage), units (USD)}`; description says
**24 kHz WAV**. Same family: `google/gemini-3.8-flash-lite-tts`, also `elevenlabs/eleven-v4`,
`bytedance/seed-tts-3.0`, `microsoft/mai-voice-2`. ElevenLabs older: `text`, `custom_voice_id`
(https://docs.sunra.ai/multimodal/elevenlabs-voices.md).

### Native spoken dialogue in video (2026-11-28)

- **OpenRouter:** All models in A1's table have `generate_audio:true` as the current selected endpoint's
  **default** in https://openrouter.ai/api/v1/videos/models. The [video API](https://openrouter.ai/docs/guides/overview/multimodal/video-generation#request-parameters)
  accepts optional `generate_audio:true`; omission uses that endpoint's default. This field is a default,
  not proof of dialogue quality or of every alternate route's capabilities. Model documentation supports native
  speech for Omni (§1 of `research.md`), [Veo 3.1 / Fast / Lite](https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing),
  [Seedance 2.0 / Fast / 2.5](https://docs.byteplus.com/en/docs/ModelArk/create-video-generation-task-api),
  [Wan 3.0](https://docs.modelstudio.console.alibabacloud.com/en/model-studio/wan3-video-generation-prompt-guide), and
  [Grok Imagine Video 1.5](https://docs.x.ai/developers/model-capabilities/video/generation).
- **Sunra:** [Seedance 2.5 image-to-video](https://platform.sunra.ai/models/bytedance/seedance-2.5/image-to-video/llms.txt)
  has optional `generate_audio` with default `true`; explicitly setting it avoids relying on the default. The
  model's dialogue support is in the [BytePlus guide](https://docs.byteplus.com/en/docs/modelark/seedance-2-5-prompt-guide).
  Omni supports speech at the Google model level, but its [current Sunra schema](https://platform.sunra.ai/models/google/gemini-omni-1.2-flash/image-to-video/llms.txt)
  could not be fetched (HTTP 403): whether Sunra exposes an audio flag and passes speech through is **UNCONFIRMED**.
  Sunra's Veo endpoint schema/flag is also **UNCONFIRMED**.
- **Prompting:** Google's [Omni/Veo guide](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/video/video-gen-prompt-guide)
  names each speaker and line and describes voice, tone and sounds in separate sentences. The
  [Seedance 2.0 guide](https://docs.byteplus.com/en/docs/modelark/seedance-2-0-prompt-guide) uses `{spoken words}`,
  identifies speakers and says to keep dialogue in one language; the
  [2.5 guide](https://docs.byteplus.com/en/docs/modelark/seedance-2-5-prompt-guide) supports shot time ranges,
  spoken lines and voice descriptions. The [Wan guide](https://docs.modelstudio.console.alibabacloud.com/en/model-studio/wan3-video-generation-prompt-guide)
  uses `character says: "line"`, one line per speaker, and suggests `Lip sync`.
  [xAI's guide](https://docs.x.ai/developers/model-capabilities/video/reference-to-video) shows speaker-labelled
  dialogue; its preset `reference_audios` is a direct xAI feature, **UNCONFIRMED** through OpenRouter.
  Request short lines and timings within the selected clip; exact words, timing, lip sync and voice consistency
  across clips are **UNCONFIRMED** until observed, and prompt instructions are not guarantees.

---------------------------------------------------------------------------------------------

## C. OpenAI (configurable base URL, default `https://api.openai.com/v1`)

Auth `Authorization: Bearer $OPENAI_API_KEY`. Docs under https://developers.openai.com/api/reference/ .

### C1. Image generation `POST /images/generations`
(https://developers.openai.com/api/reference/resources/images/methods/generate)
JSON: `model` (`gpt-image-2`, `gpt-image-2.5-sunburst|flare`, `gpt-image-2.6-sunburst|flare`, `gpt-image-1.5`,
`gpt-image-1-mini`...), `prompt` (<=32000), `size`, `quality` (`low|medium|high`; `xhigh|max` on 2.5 models;
default `auto`), `output_format` (`png` default, `jpeg`, `webp`), `n` 1-10, `background`, `moderation`.
Sizes: standard `1024x1024`, `1536x1024`, `1024x1536` (2:3, not 9:16), `auto`. **`gpt-image-2` and 2.5 families
accept any `WxH`**: both sides divisible by 16, ratio between 1:3 and 3:1, max `3840x2160` (>2560x1440
experimental). So an exact 9:16 such as `1152x2048` is valid by those rules (derived by me, not shown in docs).
Response: `{created, data:[{b64_json}], output_format, quality, size, usage:{input_tokens, output_tokens,
total_tokens, input_tokens_details:{text_tokens,image_tokens}, output_tokens_details?}}`. GPT image models return
**only** `b64_json` (no `url`, no `revised_prompt`). **No cost field**; cost = tokens x price (price table
UNCONFIRMED, not fetched).

### C2. Image edit with references `POST /images/edits`
(https://developers.openai.com/api/reference/resources/images/methods/edit)
Reference shows JSON body `images: [{image_url: "<URL or data URL, <=20,971,520 chars>"} | {file_id}]`, 1-16 images;
the cURL example uses **multipart** with repeated `image[]` file parts plus `model`, `prompt`. Which form is
canonical is ambiguous in the docs (JSON schema vs multipart example): **UNCONFIRMED**; multipart `image[]` is the
shown working example. Other fields: `size` (as above), `quality`, `input_fidelity` (`high|low`; omit for
`gpt-image-2`), `mask`, `n`. Response same `ImagesResponse` as C1. Multiple reference images: yes (up to 16).

### C3. TTS `POST /audio/speech`
(https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create)
JSON `{model, input (<=4096 chars), voice, instructions (<=4096; not for tts-1/-hd), response_format, speed
(0.25-4.0), stream_format ("audio"|"sse")}`. Models: `tts-1`, `tts-1-hd`, `gpt-4o-mini-tts`,
`gpt-4o-mini-tts-2025-12-15` (**all shut down 2027-01-06**). Voices: alloy, ash, ballad, coral, echo, fable, onyx,
nova, sage, shimmer, verse, marin, cedar (or custom `{"id":...}`). `response_format`: `mp3` (default), `opus`,
`aac`, `flac`, `wav`, `pcm`. Response: **binary body** (`application/octet-stream` per schema; actual
Content-Type per format UNCONFIRMED). `pcm` = 24 kHz, 16-bit signed LE mono, headerless; WAV sample rate not
stated (https://developers.openai.com/api/docs/guides/text-to-speech). No usage/cost in response; pricing is
per token/char (table UNCONFIRMED). Not async.

### C4. Video `POST /videos` (Sora) -- REMOVED
For historical shape only (no longer available since 2026-09-24): `prompt`, `model` (`sora-2`,`sora-2-pro`),
`seconds` string `"4"|"8"|"12"`, `size` `720x1280|1280x720|1024x1792|1792x1024`, `input_reference` object
(`image_url` or `file_id`; first-frame only, **no end frame, no multi-reference**), statuses `queued`,
`in_progress`, `completed`, `failed`. A mock built to this would never match a live service.
Other OpenAI-compatible hosts (OpenRouter, etc.) are not "OpenAI-compatible" for video; use A1 instead.

---------------------------------------------------------------------------------------------

## Capability matrix (confirmed unless noted)

| | OpenRouter | Sunra | OpenAI |
|---|---|---|---|
| Video 9:16 | yes (`aspect_ratio` / `size`) | yes (Omni `aspect_ratio`; Seedance via ratio/first-frame) | none (Sora removed) |
| Video 3-15 s | model-dependent (Omni 3-15) | Omni 3-15 (10 max with last frame) | none |
| Start frame | `frame_images` first_frame | `image` / `start_image` | none |
| End frame | `frame_images` last_frame | `last_image` / `end_image` | none |
| Multi reference (video) | `input_references` (per-model UNCONFIRMED) | `image_urls` (<=6 Omni), `reference_images` (<=30 Seedance) | none |
| Image 9:16 | `aspect_ratio:"9:16"` | `aspect_ratio` (Gemini) or `width/height` (GPT) | `size` arbitrary WxH on gpt-image-2+ |
| Image refs | `input_references` (3-16) | `images[]` (14-16) | `/images/edits` (<=16) |
| TTS WAV | `response_format:"wav"` (Gemini only) | Gemini 3.8 -> WAV file URL | `response_format:"wav"` (deprecating) |
| Cost in response | `usage.cost` (images, video, chat) | `units` in output (model-specific scale) | tokens only |
| Async | video only | all | none |
| Image transport | JSON, URL or data URL | JSON URL; small data URIs where allowed, or upload first | JSON data URL or multipart |

## Open gaps (UNCONFIRMED)
- OpenRouter: live `frame_images` data-URL generation; which video models accept `input_references`; exact
  `image_config` chat placement; speech cost/usage after the fact; `pcm`/`wav` sample rate.
- Sunra: valid-key acceptance of `Key` vs `Bearer`; output-URL lifetime/access; live status/result JSON for each
  model; current Omni and Veo schemas/audio flags; Nano Banana 2.1 text-to-image fields; `GET /v1/prediction/{id}`.
- OpenAI: authoritative multipart vs JSON for edits; WAV sample rate; per-token prices; whether a successor video API exists.
