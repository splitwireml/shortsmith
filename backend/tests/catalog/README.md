# Canned model catalogues

Answers for `GET /api/models` tests (`tests/test_catalog.py`) and, later, the M3 practice
server (docs/15-model-picker.md, decision 5). No test reaches the network.

Trimmed from public, key-free GETs made 2026-11-30 (docs/research-model-discovery.md): a few
real rows per file, with real values. Each answer keeps its envelope as served, and each row
only the fields `app/catalog/` reads: descriptions, translations, examples, benchmarks and
routing details are cut. A field the catalog starts reading goes back in from the samples.

| File | Answers |
|---|---|
| `openrouter_models.json` | `openrouter.ai/api/v1/models` (default text list; has `:batch`, `:free`, a router priced `-1` and a picture model) |
| `openrouter_models_image.json` | `/api/v1/models?output_modalities=image` (picture prices) |
| `openrouter_models_speech.json` | `/api/v1/models?output_modalities=speech` (speech prices; rows cut from `=all`) |
| `openrouter_videos_models.json` | `/api/v1/videos/models` |
| `openrouter_images_models.json` | `/api/v1/images/models` |
| `openrouter_audio_speech_models.json` | `/api/v1/audio/speech/models` |
| `sunra_models.json` | `api.sunra.ai/v1/models` (16 rows, more than the default page of 10) |
| `sunra_price_cards.json` | `api.sunra.ai/v1/pricing/model/{model_id}/endpoint/{endpoint}`, keyed `model_id/endpoint`; any other card is a 404 |
| `openai_models.json` | `api.openai.com/v1/models` (needs a key; written by hand in OpenAI's documented shape) |
| `own_server_models.json` | `{your server}/models` (written by hand, Ollama and vLLM style rows) |

Sunra cards keep only `display`. The texts are real (kling from the planner's samples,
seedance-2.5 from research B2), except seedream-5.5's, written so a figure whose unit
comes later in the text ("$0.30 per request (up to 4 images)") is not read as per picture.
OpenAI and your-own-server rows are made up; shutdown dates are far past (2001) or far
future (2099) so tests do not age.
