"""What every media provider shares, plus the HTTP plumbing of those other than Google.

`MediaResult` and `PaidButNotDelivered` are the answer and the paid-but-lost error of
every media call, Google's included (`media` re-exports both). OpenRouter, Sunra, OpenAI
and your own OpenAI-compatible server are plain `httpx` calls in the files beside this one
(docs/08-providers.md, API facts in docs/research-providers.md); each gets a client
built by `client()`: in practice mode always the dry-run fake (dry_run.py), whatever
.env holds, so practice never reaches the network or spends money.
"""

import asyncio
import base64
from collections.abc import Sequence
from dataclasses import dataclass

import httpx

from app.config import Config
from app.models import UnitKind
from app.providers import dry_run

# Generation can take minutes; a short HTTP timeout would cut it off.
TIMEOUT_SECONDS = 600
# Between job polls; ten minutes in all, like Google's wait for a clip.
POLL_SECONDS = 5
MAX_POLLS = 120

OPENAI_URL = "https://api.openai.com/v1"
NAMES = {
    "openrouter": "OpenRouter",
    "sunra": "Sunra",
    "openai": "OpenAI",
    "openai_compatible": "Your own server",
}
_BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "sunra": "https://api.sunra.ai",
    "openai": OPENAI_URL,
}
# Your own server (any OpenAI-compatible one) needs only its address: many local
# servers take no key.
NO_SERVER_ADDRESS = "Add your server's address under API keys."


@dataclass(frozen=True)
class MediaResult:
    data: bytes
    units: float  # seconds of video or speech, or 1 image — what the cost ledger counts
    unit_kind: UnitKind
    input_tokens: int = 0  # the call's real input tokens; 0 in practice
    cost_usd: float | None = None  # the provider's own figure, when its answer gives one


class PaidButNotDelivered(RuntimeError):
    """The provider accepted the job (and charges for it) but its file never arrived.

    Raised only after a confirmed provider response, from the wait/download
    path. The caller records the cost, then lets it propagate — the money was
    spent even though there is no file to show for it. `input_tokens` and
    `cost_usd` carry the accepted call's usage so all of it is recorded.
    """

    def __init__(
        self, message: str, *, input_tokens: int = 0, cost_usd: float | None = None
    ) -> None:
        super().__init__(message)
        self.input_tokens = input_tokens
        self.cost_usd = cost_usd


def api_key(provider: str, config: Config) -> str:
    secret = {
        "openrouter": config.openrouter_api_key,
        "sunra": config.sunra_api_key,
        "openai": config.openai_api_key,
        "openai_compatible": config.openai_compatible_api_key,
    }[provider]
    return secret.get_secret_value()


def no_key_message(provider: str) -> str:
    return (
        f"No {NAMES[provider]} key was found. Add it in Settings, under API keys, "
        "or turn practice mode on to try it for free."
    )


def client(provider: str, *, practice: bool, config: Config) -> httpx.AsyncClient:
    """A client for one provider with its base URL and key already set.

    Practice mode always gets the dry-run fake and the placeholder key. Practice
    off without a key fails here, before any request; your own server needs only
    its address. The fake is looked up on its module at call time, so a test can
    wrap it.
    """
    own_server = provider == "openai_compatible"
    base_url = config.openai_compatible_base_url if own_server else _BASE_URLS[provider]
    if practice:
        key, transport = dry_run.KEY, dry_run.transport(provider)
        # The fake answers any address; .invalid can never reach a real host.
        base_url = base_url or "https://your-server.invalid/v1"
    else:
        key, transport = api_key(provider, config), None
        if own_server and not base_url:
            raise RuntimeError(NO_SERVER_ADDRESS)
        if not key and not own_server:
            raise RuntimeError(no_key_message(provider))
    scheme = "Key" if provider == "sunra" else "Bearer"  # Sunra documents `Key …`
    return httpx.AsyncClient(
        base_url=base_url,
        transport=transport,
        headers={"Authorization": f"{scheme} {key}"} if key else {},
        timeout=TIMEOUT_SECONDS,
    )


async def follow(http: httpx.AsyncClient, provider: str, url: str) -> httpx.Response:
    """GET a link the provider handed back (a job's status, result or file), with the key.

    The key may only go to the provider's own API, so a link to any other
    scheme, host or port is refused before a request is made.
    """
    request = http.build_request("GET", url)
    if (request.url.scheme, request.url.host, request.url.port) != (
        http.base_url.scheme, http.base_url.host, http.base_url.port
    ):
        name = NAMES[provider]
        raise RuntimeError(
            f"{name} answered with a link to {request.url.host or url}, not its own API, "
            f"so it was not followed: the key goes to {name} only."
        )
    return await http.send(request)


def is_dry_run(http: httpx.AsyncClient) -> bool:
    """A practice client: it carries the dry-run key, never a real one."""
    return http.headers.get("Authorization", "").endswith(f" {dry_run.KEY}")


async def pause(http: httpx.AsyncClient) -> None:
    """Wait before asking about a job again. The dry-run fake never needs the
    wait, so a practice video is no slower than before."""
    await asyncio.sleep(0 if is_dry_run(http) else POLL_SECONDS)


def gave_up(provider: str) -> PaidButNotDelivered:
    """A job still running when the wait ends may yet finish and be charged, so it
    counts as paid; no cost was reported, so the price table prices it."""
    minutes = MAX_POLLS * POLL_SECONDS // 60
    return PaidButNotDelivered(
        f"{NAMES[provider]} was still working after {minutes} minutes, so Shortsmith "
        "stopped waiting; it may still finish and be charged. Press Retry to try again."
    )


def data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def name_references(references: Sequence[tuple[str, bytes]], prompt: str) -> str:
    """The clip prompt with its reference pictures named in order — the same
    words as Google's clip call in media.py."""
    named = " ".join(f"{i + 1}. {label}." for i, (label, _) in enumerate(references))
    return f"Reference pictures, in order: {named}\n\n{prompt}"


def said(error: object) -> str:
    """A provider's own error message (a string, or an object with one) as one short line."""
    if isinstance(error, dict):
        error = error.get("message") or error.get("code") or ""
    return " ".join(str(error or "").split())[:200]


def ok(provider: str, response: httpx.Response) -> httpx.Response:
    """The response when it succeeded; otherwise a RuntimeError of one plain sentence.
    `provider` is a provider's key, or a name for calls two providers share."""
    if response.is_success:
        return response
    name, status = NAMES.get(provider, provider), response.status_code
    if status in (401, 403):
        raise RuntimeError(
            f"{name} did not accept the key. Check it in Settings, under API keys."
        )
    if status in (402, 412):
        raise RuntimeError(
            f"{name} says the account is out of credit. Add credit there, then press Retry."
        )
    if status == 429:
        raise RuntimeError(f"{name} is busy right now. Wait a minute, then press Retry.")
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        error = None
    raise RuntimeError(f"{name} refused this: {said(error) or f'HTTP {status}'}")
