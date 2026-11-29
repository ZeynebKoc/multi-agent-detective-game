from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.config import Settings
from app.deps import get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    llm_provider: str
    debug: bool


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    # Never include secrets, model keys or scenario data here.
    return HealthResponse(
        status="ok",
        llm_provider=settings.llm_provider,
        debug=settings.debug_mode,
    )
