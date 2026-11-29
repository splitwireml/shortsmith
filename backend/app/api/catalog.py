"""GET /api/models: one provider's model list for the picker (docs/15-model-picker.md)."""

from fastapi import APIRouter, HTTPException, Request

from app import catalog

router = APIRouter()


@router.get("/models")
async def list_models(request: Request, provider: str, kind: str, refresh: bool = False) -> dict:
    if kind not in catalog.KINDS.get(provider, ()):
        raise HTTPException(422, f"There is no list of {kind} models for {provider}.")
    return await catalog.list_models(provider, kind, config=request.app.state.config,
                                     cache=request.app.state.catalog_cache, refresh=refresh)
