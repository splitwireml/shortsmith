"""Any OpenAI-compatible server: pictures and speech (docs/research-providers.md §C).

The base URL comes from OPENAI_BASE_URL (OpenAI's own by default). OpenAI has no video
since Sora shut down, so there is no clip() here; the settings API refuses it. Neither
answer carries a cost: the price table is used.
"""

import base64
from collections.abc import Sequence

import httpx

from app import providers
from app.models import UnitKind
from app.providers import MediaResult

# 9:16; GPT Image 2 and later take any WxH in multiples of 16 (research §C1).
_SIZE = "1152x2048"
# A fixed quality gives a fixed price per picture (costs.PRICES); `auto` may pick
# `max`, which costs four times as much.
_QUALITY = "high"


def _ok(response: httpx.Response) -> httpx.Response:
    return providers.ok("openai", response)


async def image(
    http: httpx.AsyncClient, prompt: str, *, model: str, references: Sequence[bytes] = ()
) -> MediaResult:
    """One picture: an edit of the references when there are any, else a new one."""
    body: dict = {"model": model, "prompt": prompt, "size": _SIZE, "quality": _QUALITY}
    path = "/images/generations"
    if references:
        path = "/images/edits"
        body["images"] = [{"image_url": providers.data_url(data)} for data in references]
    answer = _ok(await http.post(path, json=body)).json()
    try:
        data = base64.b64decode(answer["data"][0]["b64_json"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise RuntimeError("OpenAI did not return a picture. Press Retry to try again.") from None
    # Input tokens are billed too; the price table charges them.
    input_tokens = (answer.get("usage") or {}).get("input_tokens")
    return MediaResult(
        data=data,
        units=1.0,
        unit_kind=UnitKind.images,
        input_tokens=input_tokens if isinstance(input_tokens, int) else 0,
    )


async def speech(http: httpx.AsyncClient, text: str, *, model: str, voice: str) -> MediaResult:
    """The line as WAV; `voice.speak` measures it."""
    body = {"model": model, "input": text, "voice": voice, "response_format": "wav"}
    response = _ok(await http.post("/audio/speech", json=body))
    return MediaResult(data=response.content, units=0.0, unit_kind=UnitKind.audio_seconds)
