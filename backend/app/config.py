"""Paths and secrets, read from the repo-root `.env` at runtime.

Nothing here runs at import time beyond defining the class, so importing
this module never opens `.env`. Every key is a SecretStr so it cannot
leak through a repr or a log line; code that needs one (S2) calls
`get_secret_value()` on it.
"""

import os
import re
import tempfile
from pathlib import Path
from typing import Self

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


def is_clean_address(address: str) -> bool:
    """An http(s) server address with no username, password, query or fragment, and
    nothing dotenv would expand on the next start: safe to save, show and call."""
    clean = re.fullmatch(r"https?://[^/@?#\s]+(?:/[^?#\s]*)?", address)
    return bool(clean) and "${" not in address


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        populate_by_name=True,  # allow the gemini_api_key= kwarg next to the env aliases
        extra="ignore",
    )

    # Different Google tools use different names for the same key; accept both
    # so nobody has to open .env to find out which one is in there.
    gemini_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    # Other providers (docs/08, docs/15): env OPENROUTER_API_KEY, SUNRA_API_KEY, OPENAI_API_KEY
    # (OpenAI's only), and your own OpenAI-compatible server's OPENAI_COMPATIBLE_BASE_URL and
    # optional OPENAI_COMPATIBLE_API_KEY. OPENAI_BASE_URL no longer steers OpenAI; see below.
    openrouter_api_key: SecretStr = SecretStr("")
    sunra_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: SecretStr = SecretStr("")
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    env_path: Path = REPO_ROOT / ".env"
    credentials_path: Path = REPO_ROOT / "credentials.json"
    data_dir: Path = REPO_ROOT / "data"
    repo_dir: Path = REPO_ROOT
    update_failed: str = ""
    # Tests turn the background worker loop off and drive every step
    # themselves; start-up recovery still runs either way.
    run_worker: bool = True
    # The built SvelteKit app FastAPI serves (S5); a missing folder
    # just means API only. Tests point this at a temp folder.
    frontend_dir: Path = REPO_ROOT / "frontend" / "build"

    @model_validator(mode="after")
    def _your_servers_address(self) -> Self:
        address = self.openai_compatible_base_url.strip()
        # OPENAI_BASE_URL once pointed OpenAI's calls at any server. OpenAI now always
        # goes to OpenAI, so an old custom address is read as your own server's.
        old = self.openai_base_url.strip()
        if not address and old.rstrip("/") != "https://api.openai.com/v1":
            address = old
        # The keys page's check, for every source: an address with a password in it,
        # say, counts as none, so it is never shown or called.
        self.openai_compatible_base_url = address if is_clean_address(address) else ""
        return self

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def youtube_token_path(self) -> Path:
        return self.data_dir / "youtube_token.json"


def save_keys(config: Config, values: dict[str, str]) -> None:
    if not values:
        return

    path = config.env_path
    try:
        with path.open(encoding="utf-8", newline="") as env:
            lines = env.readlines()
    except FileNotFoundError:
        lines = []

    replacements = {field.upper(): value for field, value in values.items()}
    seen: set[str] = set()
    updated = []
    for line in lines:
        name, equals, _ = line.partition("=")
        name = name.strip().removeprefix("export ").strip()
        if equals and name == "GOOGLE_API_KEY" and "GEMINI_API_KEY" in replacements:
            continue
        if equals and name in replacements:
            seen.add(name)
            ending = line[len(line.rstrip("\r\n")):]
            line = f"{name}={replacements[name]}{ending}"
        updated.append(line)

    for name, value in replacements.items():
        if name not in seen:
            if updated and not updated[-1].endswith(("\r", "\n")):
                updated.append("\n")
            updated.append(f"{name}={value}\n")

    # shortcut: no save lock for one local user, add one if concurrent edits are supported.
    temp = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
    )
    temp_path = Path(temp.name)
    try:
        with temp:
            temp.writelines(updated)
        temp_path.chmod(0o600)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)

    for field, value in values.items():
        secret = field.endswith("_api_key") or field == "google_client_secret"
        setattr(config, field, SecretStr(value) if secret else value)
