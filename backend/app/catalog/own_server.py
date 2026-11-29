"""Your own server (OpenAI-compatible): `{address}/models` gives ids only (decision 16)."""

import httpx

from app.catalog.rows import row
from app.config import Config


async def models(kind: str, config: Config, http: httpx.AsyncClient) -> list[dict]:
    # Only the server's own key, and only when it has one: OPENAI_API_KEY never goes here.
    key = config.openai_compatible_api_key.get_secret_value()
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    address = config.openai_compatible_base_url.strip().rstrip("/")
    response = await http.get(f"{address}/models", headers=headers)
    response.raise_for_status()
    rows = []
    # ponytail: no kinds or prices here, so every id shows for every kind, suggested at $0
    # (a local server is free).
    for model in response.json()["data"]:
        model_id = model["id"]
        maker = model_id.split("/")[0] if "/" in model_id else model.get("owned_by") or ""
        rows.append(row(model_id, model_id, maker, maker, kind=kind,
                        created=model.get("created"), suggested=0))
    return rows
