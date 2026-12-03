"""Shared request validation for case and visit routers."""

from fastapi import HTTPException
from schemas import CaseChecklistItem, SaveVisitRequest


def _clean_inspector(value: str) -> str:
    inspector = value.strip()
    if not inspector:
        raise HTTPException(status_code=422, detail="Inspector is required.")
    return inspector


def _clean_reviewer(value: str) -> str:
    reviewer = value.strip()
    if not reviewer:
        raise HTTPException(status_code=422, detail="Reviewer is required.")
    return reviewer


def _normalize_case_checklist(
    items: list[CaseChecklistItem],
) -> list[dict]:
    checklist = []
    for item in items:
        values = item.model_dump()
        values["finding"] = item.finding.strip()
        values["corrective_action"] = item.corrective_action.strip()
        if not values["finding"] or not values["corrective_action"]:
            raise HTTPException(
                status_code=422,
                detail="Checklist findings and actions cannot be blank.",
            )
        if item.suggested_by_ai and not item.inspector_verified:
            raise HTTPException(
                status_code=422,
                detail="Review and approve each AI suggestion before saving the checklist.",
            )
        checklist.append(values)
    return checklist


def _normalize_visit_checklist(
    request: SaveVisitRequest,
    submit: bool,
) -> list[dict]:
    checklist = []
    for item in request.checklist:
        values = item.model_dump()
        values["finding"] = item.finding.strip()
        values["corrective_action"] = item.corrective_action.strip()
        values["observations"] = item.observations.strip()
        if not values["finding"] or not values["corrective_action"]:
            raise HTTPException(
                status_code=422,
                detail="Checklist findings and actions cannot be blank.",
            )
        if submit and not values["observations"]:
            raise HTTPException(
                status_code=422,
                detail="Inspector observations are required for every checklist item.",
            )
        if submit and item.suggested_by_ai and not item.inspector_verified:
            raise HTTPException(
                status_code=422,
                detail="Review and approve each AI suggestion before submitting.",
            )
        checklist.append(values)
    return checklist
