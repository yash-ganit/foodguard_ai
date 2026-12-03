"""Pydantic request and response models for the FoodGuard API."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class ApiKeyRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=200)


class DashboardCase(BaseModel):
    id: str
    establishment: str
    address: str
    risk: str
    status: str
    inspector: str | None
    due: str
    due_date: str
    closed_at: str | None = None


class CaseSummary(BaseModel):
    open_cases: int
    awaiting_visit: int
    high_risk: int
    under_review: int = 0
    awaiting_followup: int = 0
    closed_cases: int = 0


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


class ChecklistSuggestionsResponse(BaseModel):
    checklist: list[CaseChecklistItem]
    source: Literal["ai", "fallback"]


class ViolationSummary(BaseModel):
    inspection_id: int
    violation_count: int
    summary: str
    model: str


class SummaryJobAccepted(BaseModel):
    job_id: str
    status: str


class SummaryJobStatus(BaseModel):
    job_id: str
    status: str
    result: dict | None = None


class CaseStatusCount(BaseModel):
    status: str
    count: int


class CaseTiming(BaseModel):
    overdue_count: int
    avg_days_to_close: float | None


class ViolationBreakdownItem(BaseModel):
    code: int
    description: str
    tier: str
    citation_count: int
    repeat_count: int


class ViolationTierTotal(BaseModel):
    tier: str
    count: int


class TopEstablishment(BaseModel):
    establishment_key: str
    name: str
    facility_type: str | None
    violation_count: int


class FacilityTypeBreakdown(BaseModel):
    facility_type: str
    establishment_count: int
    fail_count: int
    inspection_count: int


class AnalyticsData(BaseModel):
    case_status_breakdown: list[CaseStatusCount]
    case_timing: CaseTiming
    top_violations: list[ViolationBreakdownItem]
    violation_tier_totals: list[ViolationTierTotal]
    top_establishments: list[TopEstablishment]
    facility_type_breakdown: list[FacilityTypeBreakdown]
