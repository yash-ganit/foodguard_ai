"""API key authentication endpoints."""

import os

from fastapi import APIRouter, HTTPException
from schemas import ApiKeyRequest

API_KEY = os.getenv("FOODGUARD_API_KEY", "foodguard-demo")

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(request: ApiKeyRequest) -> dict:
    if request.api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key.")
    return {"status": "ok"}


@router.get("/whoami")
def whoami() -> dict:
    return {"key_configured": True}
