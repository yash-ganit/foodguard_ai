import logging
import time
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import AsyncIterator, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.middleware.base import RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from ai_resources import ai_resource_session
from logging_config import configure_logging
from repositories import (
    create_inspection_case,
    create_inspection_visit,
    inspection_exists,
    initialize_lakebase,
    list_case_visits,
    load_dashboard,
    read_case_checklist as load_case_checklist,
    read_case_supervisor_review,
    read_establishment_checklist_context,
    read_visit,
    read_establishment_inspections,
    read_open_case_establishment_key,
    read_inspection_violations,
    save_inspection_visit,
    start_inspection_visit,
    search_gold_establishments,
    update_case_assignment,
    update_case_checklist as persist_case_checklist,
    record_supervisor_review,
    verify_gold_tables,
)
from summarizer import (
    OLLAMA_MODEL,
    recommend_corrective_actions,
    summarize_violations,
)

configure_logging()
logger = logging.getLogger(__name__)


class DashboardCase(BaseModel):
    id: str
    establishment: str
    address: str
    risk: str
    status: str
    inspector: str | None
    due: str
    due_date: str


class CaseSummary(BaseModel):
    open_cases: int
    awaiting_visit: int
    high_risk: int


class CaseAssignmentRequest(BaseModel):
    inspector: str = Field(min_length=1, max_length=100)
    due_date: date


class CaseChecklistItem(BaseModel):
    finding: str = Field(min_length=1, max_length=500)
    corrective_action: str = Field(min_length=1, max_length=1000)
    suggested_by_ai: bool = False
    inspector_verified: bool = False


class UpdateCaseChecklistRequest(BaseModel):
    checklist: list[CaseChecklistItem] = Field(min_length=1, max_length=50)


class CreateCaseRequest(BaseModel):
    inspection_id: int
    inspector: str | None = Field(default=None, max_length=100)
    due_date: date
    checklist: list[CaseChecklistItem] = Field(min_length=1, max_length=50)


class CaseRecord(BaseModel):
    case_id: str
    inspection_id: int
    status: str
    inspector: str | None
    due_date: date
    checklist: list[CaseChecklistItem] = Field(default_factory=list)


class CreateVisitRequest(BaseModel):
    visit_type: Literal["Scheduled", "Surprise"]
    visit_date: date


class SaveChecklistItem(BaseModel):
    finding: str = Field(min_length=1, max_length=500)
    corrective_action: str = Field(min_length=1, max_length=1000)
    status: Literal[
        "Completed",
        "Partially Completed",
        "Not Completed",
        "Not Verified",
    ]
    observations: str = Field(default="", max_length=2000)
    suggested_by_ai: bool = False
    inspector_verified: bool = False


class ChecklistItem(SaveChecklistItem):
    verified_by: str | None = None
    verified_at: datetime | None = None


class SaveVisitRequest(BaseModel):
    observations: str = Field(default="", max_length=5000)
    checklist: list[SaveChecklistItem] = Field(min_length=1, max_length=50)


class InspectionVisit(BaseModel):
    visit_id: str
    case_id: str
    visit_type: Literal["Scheduled", "Surprise"]
    visit_date: date
    status: Literal["Draft", "In Progress", "Submitted"]
    observations: str
    submitted_at: str | None
    checklist: list[ChecklistItem]


class CaseSupervisorReview(BaseModel):
    case_id: str
    visit: InspectionVisit


class SupervisorReviewRequest(BaseModel):
    reviewed_by: str = Field(min_length=1, max_length=100)
    review_notes: str = Field(min_length=1, max_length=2000)
    decision: Literal["approve", "request_followup"]


class SupervisorReviewResponse(BaseModel):
    case_id: str
    status: str
    decision: Literal["approve", "request_followup"]


class VisitSummary(BaseModel):
    visit_id: str
    case_id: str
    visit_type: Literal["Scheduled", "Surprise"]
    visit_date: date
    status: Literal["Draft", "In Progress", "Submitted"]
    observations: str
    submitted_at: str | None


class DashboardData(BaseModel):
    cases: list[DashboardCase]
    summary: CaseSummary


class HistoricEstablishment(BaseModel):
    establishment_key: str
    license_no: str | None
    name: str
    facility_type: str | None
    address: str
    last_inspection_date: str | None
    risk: str
    latest_result: str | None
    inspection_count: int


class EstablishmentSearchResponse(BaseModel):
    establishments: list[HistoricEstablishment]
    has_more: bool


class EstablishmentInspection(BaseModel):
    inspection_id: int
    date: str | None
    inspection_type: str | None
    risk: str
    result: str | None
    violation_count: int
    critical_count: int
    case_id: str | None
    case_status: str | None


class ViolationSummary(BaseModel):
    inspection_id: int
    violation_count: int
    summary: str
    model: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting FoodGuard API")
    initialize_lakebase()
    verify_gold_tables()
    logger.info("FoodGuard API startup checks completed")
    yield
    logger.info("Stopping FoodGuard API")


app = FastAPI(title="FoodGuard API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_methods=["GET", "POST", "PATCH", "PUT"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    started_at = time.perf_counter()
    logger.debug(
        "Request started method=%s path=%s",
        request.method,
        request.url.path,
    )
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Request failed method=%s path=%s",
            request.method,
            request.url.path,
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    log = logger.error if response.status_code >= 500 else logger.info
    log(
        "Request completed method=%s path=%s status=%s duration_ms=%.1f",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/dashboard", response_model=DashboardData)
def read_dashboard() -> dict:
    return load_dashboard()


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


@app.post("/api/cases", response_model=CaseRecord, status_code=201)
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


def _checklist_suggestions(context: dict) -> list[dict]:
    if not context["violations"] and not context["has_case_checklist_context"]:
        return []
    with ai_resource_session():
        recommendations = recommend_corrective_actions(
            context["establishment_key"],
            context["violations"],
            history_context=context["history_context"],
        )
    logger.debug(
        "Generated checklist suggestions establishment_key=%s count=%d",
        context["establishment_key"],
        len(recommendations),
    )
    return [
        {
            **item,
            "suggested_by_ai": True,
            "inspector_verified": False,
        }
        for item in recommendations
    ]


@app.get(
    "/api/establishments/{establishment_key}/checklist-suggestions",
    response_model=list[CaseChecklistItem],
)
def get_establishment_checklist_suggestions(
    establishment_key: int,
) -> list[dict]:
    context = read_establishment_checklist_context(establishment_key)
    if context is None:
        raise HTTPException(
            status_code=404,
            detail="Establishment inspection history not found.",
        )
    return _checklist_suggestions(context)


@app.patch("/api/cases/{case_id}/assignment", response_model=CaseRecord)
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


@app.get(
    "/api/cases/{case_id}/checklist",
    response_model=list[CaseChecklistItem],
)
def get_case_checklist(case_id: str) -> list[dict]:
    checklist = load_case_checklist(case_id)
    if checklist is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return checklist


@app.put(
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


@app.get(
    "/api/cases/{case_id}/checklist-suggestions",
    response_model=list[CaseChecklistItem],
)
def get_case_checklist_suggestions(case_id: str) -> list[dict]:
    establishment_key = read_open_case_establishment_key(case_id)
    if establishment_key is None:
        raise HTTPException(status_code=404, detail="Open case not found.")
    context = read_establishment_checklist_context(establishment_key)
    if context is None:
        raise HTTPException(
            status_code=404,
            detail="Establishment inspection history not found.",
        )
    return _checklist_suggestions(context)


@app.get(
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


@app.post(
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


@app.post(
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


@app.get(
    "/api/cases/{case_id}/visits",
    response_model=list[VisitSummary],
)
def get_case_visits(case_id: str) -> list[dict]:
    visits = list_case_visits(case_id)
    if visits is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return visits


@app.get("/api/visits/{visit_id}", response_model=InspectionVisit)
def get_visit(visit_id: str) -> dict:
    visit = read_visit(visit_id)
    if visit is None:
        raise HTTPException(status_code=404, detail="Visit not found.")
    return visit


@app.post("/api/visits/{visit_id}/start", response_model=InspectionVisit)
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


@app.put("/api/visits/{visit_id}", response_model=InspectionVisit)
def save_visit_draft(visit_id: str, request: SaveVisitRequest) -> dict:
    return _save_visit(visit_id, request, submit=False)


@app.post("/api/visits/{visit_id}/submit", response_model=InspectionVisit)
def submit_visit(visit_id: str, request: SaveVisitRequest) -> dict:
    return _save_visit(visit_id, request, submit=True)


@app.get(
    "/api/establishments/search",
    response_model=EstablishmentSearchResponse,
)
def search_establishments(
    q: str = Query(min_length=2, max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict:
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(
            status_code=422,
            detail="Search query must contain at least two characters.",
        )
    result = search_gold_establishments(query, limit, offset)
    logger.debug(
        "Searched establishments result_count=%d has_more=%s",
        len(result["establishments"]),
        result["has_more"],
    )
    return result


@app.get(
    "/api/establishments/{establishment_key}/inspections",
    response_model=list[EstablishmentInspection],
)
def list_establishment_inspections(
    establishment_key: int,
) -> list[dict]:
    return read_establishment_inspections(establishment_key)


@app.post(
    "/api/inspections/{inspection_id}/violation-summary",
    response_model=ViolationSummary,
)
def create_violation_summary(inspection_id: int) -> dict:
    violations = read_inspection_violations(inspection_id)
    if violations is None:
        raise HTTPException(status_code=404, detail="Inspection not found.")
    if not violations:
        return {
            "inspection_id": inspection_id,
            "violation_count": 0,
            "summary": "No cited violations were recorded for this inspection.",
            "model": OLLAMA_MODEL,
        }
    with ai_resource_session():
        summary = summarize_violations(inspection_id, violations)
    logger.info(
        "Summarized inspection violations inspection_id=%s count=%d",
        inspection_id,
        len(violations),
    )
    return {
        "inspection_id": inspection_id,
        "violation_count": len(violations),
        "summary": summary,
        "model": OLLAMA_MODEL,
    }
