"""Async AI summary jobs with a rule-based graceful fallback."""

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from typing import Any
from uuid import uuid4

from ai_resources import ai_resource_session
from repositories import (
    establishment_key_for_inspection,
    read_establishment_checklist_context,
    read_inspection_violations,
    read_similar_establishment_context,
)
from summarizer import recommend_corrective_actions, summarize_violations

logger = logging.getLogger(__name__)

MAX_FALLBACK_ITEMS = 5
NO_VIOLATIONS_SUMMARY = (
    "No cited violations were recorded for this inspection."
)
GENERIC_CHECKLIST_GUIDELINES = [
    (
        "Check whether hand sinks are stocked with soap and paper towels and "
        "kept free of obstructions.",
        "If confirmed missing or blocked, restock hand-washing supplies "
        "and clear access to the hand sink immediately.",
    ),
    (
        "Check whether cold holding units maintain potentially hazardous "
        "food at or below 41F.",
        "If confirmed above 41F, relocate affected food to a working unit "
        "and recalibrate or repair the cold holding equipment.",
    ),
    (
        "Check whether food-contact surfaces and utensils are cleaned and "
        "sanitized on the required schedule.",
        "If confirmed lapses exist, retrain staff on the cleaning and "
        "sanitizing schedule and document the correction.",
    ),
    (
        "Check whether pest control measures are in place with no signs of "
        "insect or rodent activity near food storage.",
        "If confirmed activity is present, engage pest control and seal "
        "entry points before the next service.",
    ),
    (
        "Check whether food and chemical storage areas are correctly "
        "labeled and physically separated.",
        "If confirmed mislabeled or comingled, relabel and relocate "
        "items to prevent cross-contamination.",
    ),
]

_jobs: dict[int, dict[str, Any]] = {}
_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ai-job")


def _job_timeout_seconds() -> int:
    return int(os.getenv("AI_JOB_TIMEOUT_SECONDS", "120"))


def _safe_similar_establishments(inspection_id: int) -> list[dict[str, Any]]:
    """Best-effort peer lookup for fallback paths; never raises.

    This runs inside an already-degraded path (the model or primary lookup
    already failed), so a second failure here must not prevent the
    rule-based fallback from returning a result: any exception, including a
    slow/failed live Databricks round-trip, is caught and just means Tier B
    (peer data) is unavailable; the rule-based generic checklist (Tier C)
    still covers it.
    """
    try:
        establishment_key = establishment_key_for_inspection(inspection_id)
        return read_similar_establishment_context(establishment_key) if establishment_key else []
    except Exception:
        logger.exception("Could not load similar establishments for fallback")
        return []


def checklist_suggestions(context: dict) -> list[dict]:
    """AI checklist suggestions from an establishment context.

    Combines three ranked sources: this establishment's own violation and
    case history (strongest), similar nearby establishments of the same
    facility type (secondary), and general food-safety guidelines (always
    available baseline). Only returns empty if the model and knowledge base
    both fail to produce anything grounded, never merely because this
    establishment itself has a clean history.
    """
    with ai_resource_session():
        recommendations = recommend_corrective_actions(
            context["establishment_key"],
            context["violations"],
            history_context=context["history_context"],
            similar_establishments=context.get("similar_establishments"),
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


def checklist_suggestions_with_fallback(context: dict) -> tuple[list[dict], str]:
    """Synchronous checklist suggestions for direct endpoint use.

    Wraps ``checklist_suggestions`` so a knowledge-base or model failure
    (for example a not-yet-built RAG index) degrades to the rule-based
    fallback instead of a 500. Used by endpoints that call for suggestions
    directly, outside the async summary-job path which already has this
    protection.

    Returns (checklist, source) where source is "ai" or "fallback", so
    callers can surface the degraded state to the user instead of
    presenting a rule-based checklist as a full AI recommendation.
    """
    try:
        return checklist_suggestions(context), "ai"
    except Exception:
        logger.exception(
            "AI checklist suggestions failed establishment_key=%s; using fallback",
            context.get("establishment_key"),
        )
        fallback = fallback_suggestions(
            context.get("violations", []),
            context.get("similar_establishments"),
        )
        return fallback, "fallback"


def fallback_suggestions(
    violations: list[dict[str, Any]],
    similar_establishments: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Rule-based corrective-action suggestions, used when the model is
    unavailable. Prefers this establishment's own cited violations, then
    similar establishments' violations, then falls back to a hardcoded
    generic food-safety checklist so the result is never empty.
    """
    suggestions: list[dict[str, Any]] = []
    seen: set[str] = set()

    peer_violations = [
        violation
        for peer in (similar_establishments or [])
        for violation in peer.get("violations", [])
    ]
    source_violations = violations or peer_violations

    for violation in source_violations:
        description = (violation.get("description") or "").strip()
        if not description:
            description = f"cited violation {violation.get('code')}"
        finding = f"Check whether {description[0].lower() + description[1:]} has been corrected."
        if finding in seen:
            continue
        seen.add(finding)
        suggestions.append(
            {
                "finding": finding,
                "corrective_action": (
                    "If confirmed, correct the cited condition, verify against "
                    "the food-safety requirement it cites, and document the "
                    "corrective steps taken."
                ),
                "suggested_by_ai": True,
                "inspector_verified": False,
            }
        )
        if len(suggestions) >= MAX_FALLBACK_ITEMS:
            break

    if not suggestions:
        for finding, corrective_action in GENERIC_CHECKLIST_GUIDELINES[
            :MAX_FALLBACK_ITEMS
        ]:
            suggestions.append(
                {
                    "finding": finding,
                    "corrective_action": corrective_action,
                    "suggested_by_ai": True,
                    "inspector_verified": False,
                }
            )
    return suggestions


def fallback_summary(
    inspection_id: int,
    violations: list[dict[str, Any]],
) -> str:
    if not violations:
        return (
            f"The AI model did not respond for inspection {inspection_id}; "
            "review the inspection citations manually."
        )
    critical = [item for item in violations if item.get("tier") == "critical"]
    repeats = [item for item in violations if item.get("repeat")]
    codes = ", ".join(str(item.get("code")) for item in violations)
    return (
        f"Rule-based summary of inspection {inspection_id}: "
        f"{len(violations)} cited violations (codes {codes}), including "
        f"{len(critical)} critical and {len(repeats)} repeat citations. "
        "The AI summary was unavailable, so review the full citation list."
    )


def _finish(job: dict[str, Any], result: dict[str, Any]) -> None:
    with _lock:
        if job["status"] != "running":
            return
        job["status"] = "done"
        job["result"] = result


def _finish_error(job: dict[str, Any]) -> None:
    with _lock:
        if job["status"] != "running":
            return
        job["status"] = "error"
        job["result"] = None


def _run_summary_job(inspection_id: int, job: dict[str, Any]) -> None:
    violations: list[dict[str, Any]] = []
    try:
        loaded = read_inspection_violations(inspection_id)
        if loaded is None:
            _finish_error(job)
            return
        violations = loaded
        if not violations:
            _finish(
                job,
                {
                    "summary": NO_VIOLATIONS_SUMMARY,
                    "suggested_checklist": [],
                    "source": "ai",
                },
            )
            return
        with ai_resource_session():
            summary = summarize_violations(inspection_id, violations)
    except Exception:
        logger.exception(
            "AI summary job failed inspection_id=%s; using fallback",
            inspection_id,
        )
        similar = _safe_similar_establishments(inspection_id)
        _finish(
            job,
            {
                "summary": fallback_summary(inspection_id, violations),
                "suggested_checklist": fallback_suggestions(violations, similar),
                "source": "fallback",
            },
        )
        return

    suggested: list[dict[str, Any]] = []
    try:
        establishment_key = (
            establishment_key_for_inspection(inspection_id) or inspection_id
        )
        context = read_establishment_checklist_context(establishment_key)
        suggested = checklist_suggestions(context) if context else []
    except Exception:
        logger.exception(
            "AI checklist suggestions failed inspection_id=%s; using fallback",
            inspection_id,
        )
        similar = _safe_similar_establishments(inspection_id)
        suggested = fallback_suggestions(violations, similar)

    _finish(
        job,
        {
            "summary": summary,
            "suggested_checklist": suggested,
            "source": "ai",
        },
    )


def _watch(future, inspection_id: int, job: dict[str, Any]) -> None:
    try:
        future.result(timeout=_job_timeout_seconds())
    except FutureTimeoutError:
        logger.warning(
            "AI summary job timed out inspection_id=%s; using fallback",
            inspection_id,
        )
        violations = []
        try:
            violations = read_inspection_violations(inspection_id) or []
        except Exception:
            logger.exception("Could not reload violations for fallback")
        similar = _safe_similar_establishments(inspection_id)
        _finish(
            job,
            {
                "summary": fallback_summary(inspection_id, violations),
                "suggested_checklist": fallback_suggestions(violations, similar),
                "source": "fallback",
            },
        )
    except Exception:
        logger.exception(
            "AI summary job crashed inspection_id=%s; using fallback",
            inspection_id,
        )
        similar = _safe_similar_establishments(inspection_id)
        _finish(
            job,
            {
                "summary": fallback_summary(inspection_id, []),
                "suggested_checklist": fallback_suggestions([], similar),
                "source": "fallback",
            },
        )


def start_summary_job(inspection_id: int) -> tuple[dict[str, Any], bool]:
    """Start (or return the existing) summary job for an inspection.

    Returns (job, started) where started is False when a job already exists.
    """
    with _lock:
        job = _jobs.get(inspection_id)
        if job is not None:
            return job, False
        job = {
            "job_id": f"SJ-{uuid4().hex[:8].upper()}",
            "status": "running",
            "result": None,
        }
        _jobs[inspection_id] = job

    future = _executor.submit(_run_summary_job, inspection_id, job)
    threading.Thread(
        target=_watch,
        args=(future, inspection_id, job),
        daemon=True,
        name=f"ai-job-watch-{inspection_id}",
    ).start()
    return job, True


def get_summary_job(inspection_id: int) -> dict[str, Any] | None:
    with _lock:
        return _jobs.get(inspection_id)
