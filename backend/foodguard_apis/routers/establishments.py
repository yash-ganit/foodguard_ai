"""Establishment search, history, and checklist suggestions."""

import logging

import ai_jobs
from fastapi import APIRouter, HTTPException, Query
from repositories import (
    list_facility_types,
    read_establishment_checklist_context,
    read_establishment_inspections,
    search_gold_establishments,
)
from schemas import (
    ChecklistSuggestionsResponse,
    EstablishmentInspection,
    EstablishmentSearchResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/establishments", tags=["establishments"])


@router.get("/search", response_model=EstablishmentSearchResponse)
def search_establishments(
    q: str = Query(default="", max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    facility_type: str | None = Query(default=None, max_length=100),
    since: str | None = Query(
        default=None,
        description="ISO date (YYYY-MM-DD); matches establishments whose "
        "latest inspection is on or after this date.",
    ),
) -> dict:
    query = q.strip()
    result = search_gold_establishments(
        limit,
        offset,
        query=query,
        facility_type=facility_type,
        since_date=since,
    )
    logger.debug(
        "Searched establishments result_count=%d has_more=%s",
        len(result["establishments"]),
        result["has_more"],
    )
    return result


@router.get("/facility-types", response_model=list[str])
def get_facility_types() -> list[str]:
    return list_facility_types()


@router.get(
    "/{establishment_key}/inspections",
    response_model=list[EstablishmentInspection],
)
def list_establishment_inspections(
    establishment_key: int,
) -> list[dict]:
    return read_establishment_inspections(establishment_key)


@router.get(
    "/{establishment_key}/checklist-suggestions",
    response_model=ChecklistSuggestionsResponse,
)
def get_establishment_checklist_suggestions(
    establishment_key: int,
) -> dict:
    context = read_establishment_checklist_context(establishment_key)
    if context is None:
        raise HTTPException(
            status_code=404,
            detail="Establishment inspection history not found.",
        )
    checklist, source = ai_jobs.checklist_suggestions_with_fallback(context)
    return {"checklist": checklist, "source": source}
