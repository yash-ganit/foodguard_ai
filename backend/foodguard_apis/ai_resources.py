import os
from contextlib import contextmanager
from typing import Iterator

import requests
from fastapi import HTTPException

COORDINATOR_URL = os.getenv("AI_RESOURCE_COORDINATOR_URL", "").rstrip("/")


def _switch_mode(action: str) -> None:
    try:
        response = requests.post(
            f"{COORDINATOR_URL}/ai/{action}",
            timeout=180,
        )
        response.raise_for_status()
    except requests.Timeout as error:
        raise HTTPException(
            status_code=503,
            detail="The AI resource coordinator timed out.",
        ) from error
    except requests.ConnectionError as error:
        raise HTTPException(
            status_code=503,
            detail="The AI resource coordinator is unavailable.",
        ) from error
    except requests.HTTPError as error:
        try:
            detail = response.json().get("detail", "Resource mode switch failed.")
        except ValueError:
            detail = "Resource mode switch failed."
        raise HTTPException(status_code=503, detail=detail) from error


@contextmanager
def ai_resource_session() -> Iterator[None]:
    if not COORDINATOR_URL:
        yield
        return

    _switch_mode("start")
    try:
        yield
    finally:
        _switch_mode("stop")
