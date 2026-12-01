from contextlib import asynccontextmanager
from datetime import date
from typing import AsyncIterator, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ai_resources import ai_resource_session
from repositories import (
    create_inspection_case,
    create_inspection_visit,
    inspection_exists,
    initialize_lakebase,
    list_case_visits,
    load_dashboard,
    read_case_checklist as load_case_checklist,
    read_case_supervisor_review,
    read_case_followup_context,
    read_visit,
    read_establishment_inspections,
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


class ChecklistItem(BaseModel):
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
    completion_verified: bool = False


class SaveVisitRequest(BaseModel):
    observations: str = Field(default="", max_length=5000)
    checklist: list[ChecklistItem] = Field(min_length=1, max_length=50)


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
    initialize_lakebase()
    verify_gold_tables()
    yield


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
    return {**case, "checklist": checklist}


@app.get(
    "/api/inspections/{inspection_id}/checklist-suggestions",
    response_model=list[CaseChecklistItem],
)
def get_inspection_checklist_suggestions(inspection_id: int) -> list[dict]:
    if not inspection_exists(inspection_id):
        raise HTTPException(status_code=404, detail="Inspection not found.")
    violations = read_inspection_violations(inspection_id)
    if violations is None:
        raise HTTPException(status_code=404, detail="Inspection not found.")
    if not violations:
        return []

    with ai_resource_session():
        recommendations = recommend_corrective_actions(inspection_id, violations)
    return [
        {
            **item,
            "suggested_by_ai": True,
            "inspector_verified": False,
        }
        for item in recommendations
    ]


@app.patch("/api/cases/{case_id}/assignment", response_model=CaseRecord)
def assign_case(case_id: str, request: CaseAssignmentRequest) -> dict:
    case = update_case_assignment(
        case_id,
        _clean_inspector(request.inspector),
        request.due_date,
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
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
    return saved


@app.get(
    "/api/cases/{case_id}/checklist-suggestions",
    response_model=list[CaseChecklistItem],
)
def get_case_checklist_suggestions(case_id: str) -> list[dict]:
    context = read_case_followup_context(case_id)
    if context is None:
        raise HTTPException(status_code=404, detail="Open case not found.")
    violations = read_inspection_violations(context["inspection_id"])
    if violations is None:
        raise HTTPException(status_code=404, detail="Linked inspection not found.")
    if not violations:
        return []

    with ai_resource_session():
        recommendations = recommend_corrective_actions(
            context["inspection_id"],
            violations,
            followup_context=context["outstanding_items"],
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
        if (
            submit
            and item.status == "Partially Completed"
            and not values["observations"]
        ):
            raise HTTPException(
                status_code=422,
                detail="Partially completed items require observations.",
            )
        if item.completion_verified and item.status != "Completed":
            raise HTTPException(
                status_code=422,
                detail="Only completed checklist items can be marked verified.",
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
                "Start the visit before submitting it."
                if submit
                else "Draft visit not found; submitted visits cannot be changed."
            ),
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
    return search_gold_establishments(query, limit, offset)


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
    return {
        "inspection_id": inspection_id,
        "violation_count": len(violations),
        "summary": summary,
        "model": OLLAMA_MODEL,
    }
