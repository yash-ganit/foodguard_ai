"""Case checklist persistence."""

import logging
from typing import Any

from . import connection
from .connection import CASE_CHECKLIST_TABLE, CASE_TABLE

logger = logging.getLogger(__name__)


def _case_checklist_item(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "finding": row[0],
        "corrective_action": row[1],
        "suggested_by_ai": row[2],
        "inspector_verified": row[3],
    }


def _replace_case_checklist(
    connection_: Any,
    case_id: str,
    checklist: list[dict[str, Any]],
) -> None:
    connection_.run(
        f"DELETE FROM {CASE_CHECKLIST_TABLE} WHERE case_id = :case_id",
        case_id=case_id,
    )
    for position, item in enumerate(checklist):
        connection_.run(
            f"""
            INSERT INTO {CASE_CHECKLIST_TABLE} (
                case_id, position, finding, corrective_action,
                suggested_by_ai, inspector_verified
            )
            VALUES (
                :case_id, :position, :finding, :corrective_action,
                :suggested_by_ai, :inspector_verified
            )
            """,
            case_id=case_id,
            position=position,
            finding=item["finding"],
            corrective_action=item["corrective_action"],
            suggested_by_ai=item["suggested_by_ai"],
            inspector_verified=item["inspector_verified"],
        )


def read_case_checklist(case_id: str) -> list[dict[str, Any]] | None:
    lakebase = connection.connect_lakebase()
    try:
        if not lakebase.run(
            f"SELECT 1 FROM {CASE_TABLE} WHERE case_id = :case_id",
            case_id=case_id,
        ):
            return None
        rows = lakebase.run(
            f"""
            SELECT finding, corrective_action, suggested_by_ai,
                inspector_verified
            FROM {CASE_CHECKLIST_TABLE}
            WHERE case_id = :case_id
            ORDER BY position
            """,
            case_id=case_id,
        )
        return [_case_checklist_item(row) for row in rows]
    finally:
        lakebase.close()


def update_case_checklist(
    case_id: str,
    checklist: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        if not lakebase.run(
            f"SELECT 1 FROM {CASE_TABLE} WHERE case_id = :case_id",
            case_id=case_id,
        ):
            lakebase.run("ROLLBACK")
            return None
        _replace_case_checklist(lakebase, case_id, checklist)
        rows = lakebase.run(
            f"""
            SELECT finding, corrective_action, suggested_by_ai,
                inspector_verified
            FROM {CASE_CHECKLIST_TABLE}
            WHERE case_id = :case_id
            ORDER BY position
            """,
            case_id=case_id,
        )
        result = [_case_checklist_item(row) for row in rows]
        lakebase.run("COMMIT")
        return result
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()
