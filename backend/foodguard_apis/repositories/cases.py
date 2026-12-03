"""Inspection case lifecycle persistence."""

import logging
from datetime import date
from typing import Any
from uuid import uuid4

from . import connection
from .checklists import _replace_case_checklist
from .connection import CASE_TABLE, SUPERVISOR_REVIEWS_TABLE, VISIT_TABLE
from .outbox import _enqueue_event

logger = logging.getLogger(__name__)


def _case_record(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "case_id": row[0],
        "inspection_id": int(row[1]),
        "status": row[2],
        "inspector": row[3],
        "due_date": row[4].isoformat(),
        "created_at": row[5].isoformat() if row[5] else None,
    }


def create_inspection_case(
    inspection_id: int,
    inspector: str | None,
    due_date: date,
    checklist: list[dict[str, Any]],
) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        rows = lakebase.run(
            f"""
            INSERT INTO {CASE_TABLE}
                (case_id, inspection_id, status, inspector, due_date)
            VALUES
                (:case_id, :inspection_id, 'OPEN', :inspector, :due_date)
            ON CONFLICT (inspection_id) DO NOTHING
            RETURNING case_id, inspection_id, status, inspector, due_date, created_at
            """,
            case_id=f"FG-{uuid4().hex[:8].upper()}",
            inspection_id=inspection_id,
            inspector=inspector,
            due_date=due_date,
        )
        if not rows:
            lakebase.run("ROLLBACK")
            logger.info(
                "Inspection already has a case inspection_id=%s",
                inspection_id,
            )
            return None
        case = _case_record(rows[0])
        _replace_case_checklist(lakebase, case["case_id"], checklist)
        _enqueue_event(lakebase, "case_created", case["case_id"], case)
        if inspector:
            _enqueue_event(
                lakebase,
                "case_assigned",
                case["case_id"],
                {
                    "case_id": case["case_id"],
                    "inspector": inspector,
                    "due_date": case["due_date"],
                },
            )
        lakebase.run("COMMIT")
        logger.debug(
            "Committed new case case_id=%s checklist_items=%d",
            case["case_id"],
            len(checklist),
        )
        return case
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()


def update_case_assignment(
    case_id: str,
    inspector: str,
    due_date: date,
) -> dict[str, Any] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        rows = lakebase.run(
            f"""
            UPDATE {CASE_TABLE} AS case_row
            SET inspector = :inspector, due_date = :due_date
            WHERE case_row.case_id = :case_id
                AND case_row.status IN ('OPEN', 'ASSIGNED')
                AND NOT EXISTS (
                    SELECT 1 FROM {VISIT_TABLE} AS visit
                    WHERE visit.case_id = case_row.case_id
                        AND visit.status = 'In Progress'
                )
            RETURNING case_id, inspection_id, status, inspector, due_date
            """,
            case_id=case_id,
            inspector=inspector,
            due_date=due_date,
        )
        if not rows:
            lakebase.run("ROLLBACK")
            return None
        case = _case_record(rows[0])
        _enqueue_event(
            lakebase,
            "case_assigned",
            case["case_id"],
            {
                "case_id": case["case_id"],
                "inspector": case["inspector"],
                "due_date": case["due_date"],
            },
        )
        lakebase.run("COMMIT")
        return case
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()


def read_open_case_establishment_key(case_id: str) -> int | None:
    lakebase = connection.connect_lakebase()
    try:
        rows = lakebase.run(
            f"""
            SELECT inspection_id
            FROM {CASE_TABLE}
            WHERE case_id = :case_id AND LOWER(status) <> 'closed'
            """,
            case_id=case_id,
        )
    finally:
        lakebase.close()

    if not rows:
        return None

    from .establishments import establishment_key_for_inspection

    return establishment_key_for_inspection(int(rows[0][0]))


def list_known_people() -> list[str]:
    """Distinct inspector/reviewer names already used in the system.

    This PoC has no user directory (see docs/project_context.md): names
    are free text. This surfaces the ones already seen so a supervisor can
    pick a previously used name instead of only typing a brand-new one.
    """
    lakebase = connection.connect_lakebase()
    try:
        rows = lakebase.run(
            f"""
            SELECT DISTINCT inspector FROM {CASE_TABLE}
            WHERE NULLIF(BTRIM(inspector), '') IS NOT NULL
            UNION
            SELECT DISTINCT reviewed_by FROM {SUPERVISOR_REVIEWS_TABLE}
            WHERE NULLIF(BTRIM(reviewed_by), '') IS NOT NULL
            """
        )
        return sorted({row[0] for row in rows})
    finally:
        lakebase.close()
