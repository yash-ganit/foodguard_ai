"""Inspection AI endpoints: sync violation summary and async summary jobs."""

import logging

import ai_jobs
from ai_resources import ai_resource_session
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from repositories import read_inspection_violations
from schemas import SummaryJobStatus, ViolationSummary
from summarizer import OLLAMA_MODEL, summarize_violations

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/inspections", tags=["ai"])


@router.post(
    "/{inspection_id}/violation-summary",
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


@router.post("/{inspection_id}/summary-jobs")
def create_summary_job(inspection_id: int):
    if read_inspection_violations(inspection_id) is None:
        raise HTTPException(status_code=404, detail="Inspection not found.")
    job, started = ai_jobs.start_summary_job(inspection_id)
    if not started and job["status"] == "done":
        # A completed job exists: return its cached result instead of rerunning.
        return JSONResponse(
            status_code=200,
            content={
                "job_id": job["job_id"],
                "status": job["status"],
                "result": job["result"],
            },
        )
    return JSONResponse(
        status_code=202,
        content={"job_id": job["job_id"], "status": job["status"]},
    )


@router.get(
    "/{inspection_id}/summary-jobs",
    response_model=SummaryJobStatus,
)
def get_summary_job_status(inspection_id: int) -> dict:
    job = ai_jobs.get_summary_job(inspection_id)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="No summary job has been started for this inspection.",
        )
    return {**job}
