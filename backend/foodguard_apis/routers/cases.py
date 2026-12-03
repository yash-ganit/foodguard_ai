"""Case lifecycle endpoints: create, assign, checklist, review, visits."""

import logging

import ai_jobs
from fastapi import APIRouter, HTTPException
from repositories import (
    create_inspection_case,
    create_inspection_visit,
    inspection_exists,
    list_case_visits,
    list_known_people,
    read_case_supervisor_review,
    read_establishment_checklist_context,
    read_open_case_establishment_key,
    record_supervisor_review,
    update_case_assignment,
)
from repositories import (
    read_case_checklist as load_case_checklist,
)
from repositories import (
    update_case_checklist as persist_case_checklist,
)
from schemas import (
    CaseAssignmentRequest,
    CaseChecklistItem,
    CaseRecord,
    CaseSupervisorReview,
    ChecklistSuggestionsResponse,
    CreateCaseRequest,
    CreateVisitRequest,
    InspectionVisit,
    SupervisorReviewRequest,
    SupervisorReviewResponse,
    UpdateCaseChecklistRequest,
    VisitSummary,
)

from .helpers import (
    _clean_inspector,
    _clean_reviewer,
    _normalize_case_checklist,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["cases"])


@router.get("/api/people", response_model=list[str])
def get_known_people() -> list[str]:
    """Inspector/reviewer names already used in the system, for assignment
    autocomplete. This PoC has no user directory (see
    docs/project_context.md); names remain free text, but a previously
    used name can be picked instead of retyped."""
    people = list_known_people()
    return sorted({*people, "Supervisor"})


@router.post("/api/cases", response_model=CaseRecord, status_code=201)
def create_case(request: CreateCaseRequest) -> dict:
    checklist = _normalize_case_checklist(request.checklist)
    if not inspection_exists(request.inspection_id):
        raise HTTPException(status_code=404, detail="Inspection not found.")

    inspector = request.inspector.strip() if request.inspector else None
    case = create_inspection_case(
        request.inspection_id,
        inspector or None,
        request.due_date,
        checklist,
    )
    if case is None:
        raise HTTPException(
            status_code=409,
            detail="A case already exists for this inspection.",
        )
    logger.info(
        "Created case case_id=%s inspection_id=%s checklist_items=%d",
        case["case_id"],
        request.inspection_id,
        len(checklist),
    )
    return {**case, "checklist": checklist}


@router.patch("/api/cases/{case_id}/assignment", response_model=CaseRecord)
def assign_case(case_id: str, request: CaseAssignmentRequest) -> dict:
    case = update_case_assignment(
        case_id,
        _clean_inspector(request.inspector),
        request.due_date,
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    logger.info("Assigned case case_id=%s", case_id)
    return case


@router.get(
    "/api/cases/{case_id}/checklist",
    response_model=list[CaseChecklistItem],
)
def get_case_checklist(case_id: str) -> list[dict]:
    checklist = load_case_checklist(case_id)
    if checklist is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return checklist


@router.put(
    "/api/cases/{case_id}/checklist",
    response_model=list[CaseChecklistItem],
)
def save_case_checklist(
    case_id: str,
    request: UpdateCaseChecklistRequest,
) -> list[dict]:
    checklist = _normalize_case_checklist(request.checklist)
    saved = persist_case_checklist(case_id, checklist)
    if saved is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    logger.info(
        "Updated case checklist case_id=%s items=%d",
        case_id,
        len(saved),
    )
    return saved


@router.get(
    "/api/cases/{case_id}/checklist-suggestions",
    response_model=ChecklistSuggestionsResponse,
)
def get_case_checklist_suggestions(case_id: str) -> dict:
    establishment_key = read_open_case_establishment_key(case_id)
    if establishment_key is None:
        raise HTTPException(status_code=404, detail="Open case not found.")
    context = read_establishment_checklist_context(establishment_key)
    if context is None:
        raise HTTPException(
            status_code=404,
            detail="Establishment inspection history not found.",
        )
    checklist, source = ai_jobs.checklist_suggestions_with_fallback(context)
    return {"checklist": checklist, "source": source}


@router.get(
    "/api/cases/{case_id}/supervisor-review",
    response_model=CaseSupervisorReview,
)
def get_case_supervisor_review_record(case_id: str) -> dict:
    visit = read_case_supervisor_review(case_id)
    if visit is None:
        raise HTTPException(
            status_code=409,
            detail="The case is not ready for supervisor review.",
        )
    return {"case_id": case_id, "visit": visit}


@router.post(
    "/api/cases/{case_id}/supervisor-review",
    response_model=SupervisorReviewResponse,
)
def review_case(
    case_id: str,
    request: SupervisorReviewRequest,
) -> dict:
    review_notes = request.review_notes.strip()
    if not review_notes:
        raise HTTPException(
            status_code=422,
            detail="Supervisor review notes are required.",
        )
    case = record_supervisor_review(
        case_id,
        _clean_reviewer(request.reviewed_by),
        review_notes,
        request.decision,
    )
    if case is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "The case is not ready for supervisor review. Review a "
                "completed and verified visit with no active visit."
            ),
        )
    logger.info(
        "Recorded supervisor review case_id=%s decision=%s",
        case_id,
        request.decision,
    )
    return {
        "case_id": case_id,
        "status": case["status"],
        "decision": request.decision,
    }


@router.post(
    "/api/cases/{case_id}/visits",
    response_model=InspectionVisit,
    status_code=201,
)
def create_visit(case_id: str, request: CreateVisitRequest) -> dict:
    checklist = load_case_checklist(case_id)
    if checklist is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    if not checklist:
        raise HTTPException(
            status_code=409,
            detail="Prepare and approve a case checklist before scheduling a visit.",
        )
    if any(
        item["suggested_by_ai"] and not item["inspector_verified"]
        for item in checklist
    ):
        raise HTTPException(
            status_code=409,
            detail="Review and approve each AI suggestion before scheduling a visit.",
        )
    visit = create_inspection_visit(
        case_id,
        request.visit_type,
        request.visit_date,
    )
    if visit is None:
        raise HTTPException(
            status_code=409,
            detail="The case is closed or already has an active visit.",
        )
    logger.info(
        "Created inspection visit case_id=%s visit_id=%s type=%s",
        case_id,
        visit["visit_id"],
        request.visit_type,
    )
    return visit


@router.get(
    "/api/cases/{case_id}/visits",
    response_model=list[VisitSummary],
)
def get_case_visits(case_id: str) -> list[dict]:
    visits = list_case_visits(case_id)
    if visits is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return visits
