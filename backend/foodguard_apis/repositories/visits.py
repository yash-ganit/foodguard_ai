"""Inspection visit persistence."""

import logging
from datetime import date
from typing import Any
from uuid import uuid4

from . import connection
from .connection import (
    CASE_CHECKLIST_TABLE,
    CASE_TABLE,
    CHECKLIST_TABLE,
    VISIT_TABLE,
)
from .outbox import _enqueue_event

logger = logging.getLogger(__name__)


def _visit_record(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "visit_id": row[0],
        "case_id": row[1],
        "visit_type": row[2],
        "visit_date": row[3].isoformat(),
        "status": row[4],
        "observations": row[5],
        "submitted_at": row[6].isoformat() if row[6] else None,
    }


def _load_visit(connection_: Any, visit_id: str) -> dict[str, Any] | None:
    rows = connection_.run(
        f"""
        SELECT visit_id, case_id, visit_type, visit_date, status,
            observations, submitted_at
        FROM {VISIT_TABLE}
        WHERE visit_id = :visit_id
        """,
        visit_id=visit_id,
    )
    if not rows:
        return None

    visit = _visit_record(rows[0])
    visit["checklist"] = [
        {
            "finding": row[1],
            "corrective_action": row[2],
            "status": row[3],
            "observations": row[4],
            "suggested_by_ai": row[5],
            "inspector_verified": row[6],
            "verified_by": row[7],
            "verified_at": row[8].isoformat() if row[8] else None,
        }
        for row in connection_.run(
            f"""
            SELECT item_id, finding, corrective_action, status,
                observations, suggested_by_ai, inspector_verified,
                verified_by, verified_at
            FROM {CHECKLIST_TABLE}
            WHERE visit_id = :visit_id
            ORDER BY position
            """,
            visit_id=visit_id,
        )
    ]
    return visit


def list_case_visits(case_id: str) -> list[dict[str, Any]] | None:
    lakebase = connection.connect_lakebase()
    try:
        if not lakebase.run(
            f"SELECT 1 FROM {CASE_TABLE} WHERE case_id = :case_id",
            case_id=case_id,
        ):
            return None
        return [
            _visit_record(row)
            for row in lakebase.run(
                f"""
                SELECT visit_id, case_id, visit_type, visit_date, status,
                    observations, submitted_at
                FROM {VISIT_TABLE}
                WHERE case_id = :case_id
                ORDER BY visit_date DESC, created_at DESC
                """,
                case_id=case_id,
            )
        ]
    finally:
        lakebase.close()


def read_visit(visit_id: str) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        return _load_visit(lakebase, visit_id)
    finally:
        lakebase.close()


def create_inspection_visit(
    case_id: str,
    visit_type: str,
    visit_date: date,
) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        if not lakebase.run(
            f"""
            SELECT case_id
            FROM {CASE_TABLE}
            WHERE case_id = :case_id
            FOR UPDATE
            """,
            case_id=case_id,
        ):
            lakebase.run("ROLLBACK")
            return None
        rows = lakebase.run(
            f"""
            INSERT INTO {VISIT_TABLE} (visit_id, case_id, visit_type, visit_date)
            SELECT :visit_id, case_row.case_id, :visit_type, :visit_date
            FROM {CASE_TABLE} AS case_row
            WHERE case_row.case_id = :case_id
                AND case_row.status IN ('OPEN', 'ASSIGNED', 'AWAITING_FOLLOWUP')
                AND EXISTS (
                    SELECT 1 FROM {CASE_CHECKLIST_TABLE} AS item
                    WHERE item.case_id = case_row.case_id
                )
                AND NOT EXISTS (
                    SELECT 1 FROM {CASE_CHECKLIST_TABLE} AS item
                    WHERE item.case_id = case_row.case_id
                        AND item.suggested_by_ai
                        AND NOT item.inspector_verified
                )
                AND NOT EXISTS (
                    SELECT 1 FROM {VISIT_TABLE} AS visit
                    WHERE visit.case_id = case_row.case_id
                        AND visit.status IN ('Draft', 'In Progress')
                )
            RETURNING visit_id
            """,
            visit_id=f"FV-{uuid4().hex[:8].upper()}",
            case_id=case_id,
            visit_type=visit_type,
            visit_date=visit_date,
        )
        if not rows:
            lakebase.run("ROLLBACK")
            return None
        visit_id = rows[0][0]
        lakebase.run(
            f"""
            INSERT INTO {CHECKLIST_TABLE} (
                item_id, visit_id, position, finding, corrective_action,
                status, observations, suggested_by_ai, inspector_verified
            )
            SELECT
                :item_prefix || position::TEXT, :visit_id, position,
                finding, corrective_action, 'Not Verified', '',
                suggested_by_ai, inspector_verified
            FROM {CASE_CHECKLIST_TABLE}
            WHERE case_id = :case_id
            ORDER BY position
            """,
            item_prefix=f"FC-{uuid4().hex[:8].upper()}-",
            visit_id=visit_id,
            case_id=case_id,
        )
        visit = _load_visit(lakebase, visit_id)
        lakebase.run("COMMIT")
        logger.debug(
            "Committed visit snapshot visit_id=%s checklist_items=%d",
            visit_id,
            len(visit["checklist"]),
        )
        return visit
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()


def start_inspection_visit(visit_id: str) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        case_rows = lakebase.run(
            f"""
            SELECT case_row.case_id, case_row.inspector
            FROM {VISIT_TABLE} AS visit
            JOIN {CASE_TABLE} AS case_row
                ON case_row.case_id = visit.case_id
            WHERE visit.visit_id = :visit_id
                AND visit.status = 'Draft'
                AND case_row.status IN ('ASSIGNED', 'AWAITING_FOLLOWUP')
                AND case_row.inspector IS NOT NULL
            FOR UPDATE OF case_row
            """,
            visit_id=visit_id,
        )
        if not case_rows:
            lakebase.run("ROLLBACK")
            return None

        case_id, inspector = case_rows[0]
        rows = lakebase.run(
            f"""
            UPDATE {VISIT_TABLE}
            SET status = 'In Progress'
            WHERE visit_id = :visit_id
                AND status = 'Draft'
                AND case_id = :case_id
            RETURNING visit_id
            """,
            visit_id=visit_id,
            case_id=case_id,
        )
        if not rows:
            lakebase.run("ROLLBACK")
            return None
        visit = _load_visit(lakebase, visit_id)
        if visit is None:
            raise RuntimeError(f"Could not reload started visit {visit_id}.")
        _enqueue_event(
            lakebase,
            "case_work_started",
            case_id,
            {
                "case_id": case_id,
                "visit_id": visit_id,
                "inspector": inspector,
            },
        )
        lakebase.run("COMMIT")
        return visit
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()


def save_inspection_visit(
    visit_id: str,
    observations: str,
    checklist: list[dict[str, Any]],
    submit: bool = False,
) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        status_fields = "status = 'Submitted', submitted_at = NOW(), " if submit else ""
        status_condition = (
            "status = 'In Progress'" if submit else "status IN ('Draft', 'In Progress')"
        )
        rows = lakebase.run(
            f"""
            UPDATE {VISIT_TABLE}
            SET {status_fields}observations = :observations
            WHERE visit_id = :visit_id AND {status_condition}
            RETURNING visit_id
            """,
            visit_id=visit_id,
            observations=observations,
        )
        if not rows:
            lakebase.run("ROLLBACK")
            return None

        verified_by = None
        if submit:
            inspector_rows = lakebase.run(
                f"""
                SELECT case_row.inspector
                FROM {VISIT_TABLE} AS visit
                JOIN {CASE_TABLE} AS case_row
                    ON case_row.case_id = visit.case_id
                WHERE visit.visit_id = :visit_id
                FOR UPDATE OF case_row
                """,
                visit_id=visit_id,
            )
            if not inspector_rows or not inspector_rows[0][0]:
                lakebase.run("ROLLBACK")
                return None
            verified_by = inspector_rows[0][0]

        lakebase.run(
            f"DELETE FROM {CHECKLIST_TABLE} WHERE visit_id = :visit_id",
            visit_id=visit_id,
        )
        for position, item in enumerate(checklist):
            lakebase.run(
                f"""
                INSERT INTO {CHECKLIST_TABLE} (
                    item_id, visit_id, position, finding, corrective_action,
                    status, observations, suggested_by_ai, inspector_verified,
                    verified_by, verified_at
                )
                VALUES (
                    :item_id, :visit_id, :position, :finding,
                    :corrective_action, :status, :observations,
                    :suggested_by_ai, :inspector_verified, :verified_by,
                    CASE WHEN :submit THEN NOW() ELSE NULL END
                )
                """,
                item_id=f"FC-{uuid4().hex[:8].upper()}",
                visit_id=visit_id,
                position=position,
                finding=item["finding"],
                corrective_action=item["corrective_action"],
                status=item["status"],
                observations=item["observations"],
                suggested_by_ai=item["suggested_by_ai"],
                inspector_verified=item["inspector_verified"],
                verified_by=verified_by,
                submit=submit,
            )
        visit = _load_visit(lakebase, visit_id)
        if visit is None:
            raise RuntimeError(f"Could not reload saved visit {visit_id}.")
        if submit:
            _enqueue_event(
                lakebase,
                "inspection_visit_submitted",
                # Aggregate by case: the workflow consumer resolves the
                # persisted case by aggregate_id before applying the event.
                visit["case_id"],
                visit,
            )
        lakebase.run("COMMIT")
        logger.debug(
            "Committed visit update visit_id=%s submitted=%s checklist_items=%d",
            visit_id,
            submit,
            len(checklist),
        )
        return visit
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()
