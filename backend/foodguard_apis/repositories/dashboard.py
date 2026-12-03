"""Dashboard aggregate: active cases with Gold enrichment."""

import logging
from typing import Any

from . import connection
from .connection import CASE_TABLE
from .establishments import read_gold_inspections
from .formatting import _format_due_date, _format_risk

logger = logging.getLogger(__name__)


def _read_cases() -> list[tuple[Any, ...]]:
    lakebase = connection.connect_lakebase()
    try:
        return lakebase.run(
            f"""
            SELECT case_id, inspection_id, status, inspector, due_date,
                closed_at
            FROM {CASE_TABLE}
            ORDER BY
                -- Active cases first (soonest due date), then closed
                -- cases (most recently closed first).
                CASE WHEN LOWER(status) = 'closed' THEN 1 ELSE 0 END,
                CASE WHEN LOWER(status) = 'closed' THEN NULL ELSE due_date END ASC,
                closed_at DESC NULLS LAST,
                case_id
            """
        )
    finally:
        lakebase.close()


def _read_status_counts() -> dict[str, int]:
    """Group every case by its current state in a single SQL query."""
    lakebase = connection.connect_lakebase()
    try:
        rows = lakebase.run(
            f"""
            SELECT status, COUNT(*)
            FROM {CASE_TABLE}
            GROUP BY status
            """
        )
    finally:
        lakebase.close()
    return {str(status).upper(): int(count) for status, count in rows}


def load_dashboard() -> dict[str, Any]:
    rows = _read_cases()
    inspection_ids = sorted({int(row[1]) for row in rows})
    inspections = read_gold_inspections(inspection_ids)
    cases = []

    for case_id, inspection_id, status, inspector, due_date, closed_at in rows:
        details = inspections.get(int(inspection_id), {})
        key = details.get("establishment_key", inspection_id)
        name = details.get("dba_name") or details.get("aka_name")
        address = ", ".join(
            str(part).strip()
            for part in (
                details.get("address"),
                details.get("city"),
                details.get("state"),
                details.get("zip"),
            )
            if part
        )
        cases.append(
            {
                "id": case_id,
                "establishment": name or f"Establishment {key}",
                "address": address,
                "risk": _format_risk(
                    details.get("risk_label"),
                    details.get("risk_level"),
                ),
                "status": status,
                "inspector": inspector,
                "due": _format_due_date(due_date),
                "due_date": due_date.isoformat(),
                "closed_at": closed_at.isoformat() if closed_at else None,
            }
        )

    counts = _read_status_counts()
    summary = {
        "open_cases": sum(
            count for state, count in counts.items() if state != "CLOSED"
        ),
        "closed_cases": counts.get("CLOSED", 0),
        "awaiting_visit": counts.get("OPEN", 0) + counts.get("ASSIGNED", 0),
        "high_risk": sum(
            case["risk"] == "High" and case["status"] != "CLOSED" for case in cases
        ),
        "under_review": counts.get("UNDER_REVIEW", 0),
        "awaiting_followup": counts.get("AWAITING_FOLLOWUP", 0),
    }
    return {"cases": cases, "summary": summary}
