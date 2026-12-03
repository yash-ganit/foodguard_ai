"""Supervisor review persistence."""

import logging
from typing import Any
from uuid import uuid4

from . import connection
from .cases import _case_record
from .connection import (
    CASE_TABLE,
    CHECKLIST_TABLE,
    SUPERVISOR_REVIEWS_TABLE,
    VISIT_TABLE,
)
from .outbox import _enqueue_event
from .visits import _load_visit

logger = logging.getLogger(__name__)


def read_case_supervisor_review(case_id: str) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        rows = lakebase.run(
            f"""
            SELECT visit.visit_id
            FROM {CASE_TABLE} AS case_row
            JOIN {VISIT_TABLE} AS visit
                ON visit.case_id = case_row.case_id
            WHERE case_row.case_id = :case_id
                AND case_row.status = 'UNDER_REVIEW'
                AND visit.status = 'Submitted'
                AND visit.visit_id = (
                    SELECT latest.visit_id
                    FROM {VISIT_TABLE} AS latest
                    WHERE latest.case_id = case_row.case_id
                        AND latest.status = 'Submitted'
                    ORDER BY latest.submitted_at DESC, latest.created_at DESC
                    LIMIT 1
                )
                AND EXISTS (
                    SELECT 1 FROM {CHECKLIST_TABLE} AS item
                    WHERE item.visit_id = visit.visit_id
                )
                AND NOT EXISTS (
                    SELECT 1 FROM {CHECKLIST_TABLE} AS item
                    WHERE item.visit_id = visit.visit_id
                        AND (
                            item.status <> 'Completed'
                            OR NULLIF(BTRIM(item.verified_by), '') IS NULL
                            OR item.verified_at IS NULL
                        )
                )
                AND NOT EXISTS (
                    SELECT 1 FROM {VISIT_TABLE} AS draft
                    WHERE draft.case_id = case_row.case_id
                        AND draft.status IN ('Draft', 'In Progress')
                )
            """,
            case_id=case_id,
        )
        if not rows:
            return None
        return _load_visit(lakebase, rows[0][0])
    finally:
        lakebase.close()


def record_supervisor_review(
    case_id: str,
    reviewed_by: str,
    review_notes: str,
    decision: str,
) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        case_rows = lakebase.run(
            f"""
            SELECT case_id, inspection_id, status, inspector, due_date
            FROM {CASE_TABLE}
            WHERE case_id = :case_id AND status = 'UNDER_REVIEW'
            FOR UPDATE
            """,
            case_id=case_id,
        )
        if not case_rows:
            lakebase.run("ROLLBACK")
            return None
        visit_rows = lakebase.run(
            f"""
            SELECT visit.visit_id
            FROM {VISIT_TABLE} AS visit
            WHERE visit.case_id = :case_id
                AND visit.status = 'Submitted'
                AND visit.visit_id = (
                    SELECT latest.visit_id
                    FROM {VISIT_TABLE} AS latest
                    WHERE latest.case_id = visit.case_id
                        AND latest.status = 'Submitted'
                    ORDER BY latest.submitted_at DESC, latest.created_at DESC
                    LIMIT 1
                )
                AND EXISTS (
                    SELECT 1 FROM {CHECKLIST_TABLE} AS item
                    WHERE item.visit_id = visit.visit_id
                )
                AND NOT EXISTS (
                    SELECT 1 FROM {CHECKLIST_TABLE} AS item
                    WHERE item.visit_id = visit.visit_id
                        AND (
                            item.status <> 'Completed'
                            OR NULLIF(BTRIM(item.verified_by), '') IS NULL
                            OR item.verified_at IS NULL
                        )
                )
                AND NOT EXISTS (
                    SELECT 1 FROM {VISIT_TABLE} AS active
                    WHERE active.case_id = visit.case_id
                        AND active.status IN ('Draft', 'In Progress')
                )
            """,
            case_id=case_id,
        )
        if not visit_rows:
            lakebase.run("ROLLBACK")
            return None

        review_id = f"FR-{uuid4().hex[:8].upper()}"
        visit_id = visit_rows[0][0]
        if lakebase.run(
            f"""
            SELECT review_id
            FROM {SUPERVISOR_REVIEWS_TABLE}
            WHERE case_id = :case_id AND visit_id = :visit_id
            """,
            case_id=case_id,
            visit_id=visit_id,
        ):
            lakebase.run("ROLLBACK")
            return None
        lakebase.run(
            f"""
            INSERT INTO {SUPERVISOR_REVIEWS_TABLE} (
                review_id, case_id, visit_id, reviewed_by, review_notes, decision
            )
            VALUES (
                :review_id, :case_id, :visit_id, :reviewed_by, :review_notes,
                :decision
            )
            """,
            review_id=review_id,
            case_id=case_id,
            visit_id=visit_id,
            reviewed_by=reviewed_by,
            review_notes=review_notes,
            decision=decision,
        )
        _enqueue_event(
            lakebase,
            "supervisor_reviewed",
            case_id,
            {
                "case_id": case_id,
                "review_id": review_id,
                "visit_id": visit_id,
                "decision": decision,
                "reviewed_by": reviewed_by,
                "review_notes": review_notes,
            },
        )
        lakebase.run("COMMIT")
        return _case_record(case_rows[0])
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()
