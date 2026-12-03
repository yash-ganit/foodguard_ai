"""Inspection visit endpoints."""

import logging

from fastapi import APIRouter, HTTPException
from repositories import (
    read_visit,
    save_inspection_visit,
    start_inspection_visit,
)
from schemas import InspectionVisit, SaveVisitRequest

from .helpers import _normalize_visit_checklist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/visits", tags=["visits"])


@router.get("/{visit_id}", response_model=InspectionVisit)
def get_visit(visit_id: str) -> dict:
    visit = read_visit(visit_id)
    if visit is None:
        raise HTTPException(status_code=404, detail="Visit not found.")
    return visit


@router.post("/{visit_id}/start", response_model=InspectionVisit)
def start_visit(visit_id: str) -> dict:
    visit = start_inspection_visit(visit_id)
    if visit is None:
        raise HTTPException(
            status_code=409,
            detail="Assign an inspector before starting this scheduled visit.",
        )
    logger.info("Started inspection visit visit_id=%s", visit_id)
    return visit


def _save_visit(
    visit_id: str,
    request: SaveVisitRequest,
    submit: bool,
) -> dict:
    checklist = _normalize_visit_checklist(request, submit)

    visit = save_inspection_visit(
        visit_id,
        request.observations.strip(),
        checklist,
        submit,
    )
    if visit is None:
        raise HTTPException(
            status_code=409 if submit else 404,
            detail=(
                "Start the visit and assign an inspector before submitting it."
                if submit
                else "Draft visit not found; submitted visits cannot be changed."
            ),
        )
    logger.info(
        "%s visit visit_id=%s checklist_items=%d",
        "Submitted inspection" if submit else "Saved inspection draft",
        visit_id,
        len(checklist),
    )
    return visit


@router.put("/{visit_id}", response_model=InspectionVisit)
def save_visit_draft(visit_id: str, request: SaveVisitRequest) -> dict:
    return _save_visit(visit_id, request, submit=False)


@router.post("/{visit_id}/submit", response_model=InspectionVisit)
def submit_visit(visit_id: str, request: SaveVisitRequest) -> dict:
    return _save_visit(visit_id, request, submit=True)
