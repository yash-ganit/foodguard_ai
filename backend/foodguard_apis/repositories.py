import json
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from connections import connect_gold, connect_lakebase
from kafka.config import REJECTED_TOPIC, STATE_TOPICS, TOPICS

CASE_TABLE = "public.inspection_cases"
CASE_CHECKLIST_TABLE = "public.case_checklist_items"
VISIT_TABLE = "public.inspection_visits"
CHECKLIST_TABLE = "public.visit_checklist_items"
OUTBOX_TABLE = "public.event_outbox"
CONSUMER_EVENTS_TABLE = "public.consumer_event_log"
SUPERVISOR_REVIEWS_TABLE = "public.supervisor_reviews"
ESTABLISHMENT_TABLE = "foodguard_ai.gold.dim_establishment"
INSPECTION_TABLE = "foodguard_ai.gold.fact_inspection"
INSPECTION_VIOLATION_TABLE = "foodguard_ai.gold.fact_inspection_violation"
VIOLATION_TABLE = "foodguard_ai.gold.dim_violation"

CREATE_CASE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {CASE_TABLE} (
    case_id TEXT PRIMARY KEY,
    inspection_id BIGINT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    inspector TEXT,
    due_date DATE NOT NULL,
    closed_at TIMESTAMPTZ,
    closure_reviewed_by TEXT,
    closure_review_notes TEXT
)
"""

CREATE_CASE_CHECKLIST_TABLE = f"""
CREATE TABLE IF NOT EXISTS {CASE_CHECKLIST_TABLE} (
    case_id TEXT NOT NULL REFERENCES {CASE_TABLE}(case_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    finding TEXT NOT NULL,
    corrective_action TEXT NOT NULL,
    suggested_by_ai BOOLEAN NOT NULL DEFAULT FALSE,
    inspector_verified BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (case_id, position)
)
"""

CREATE_VISIT_TABLE = f"""
CREATE TABLE IF NOT EXISTS {VISIT_TABLE} (
    visit_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES {CASE_TABLE}(case_id),
    visit_type TEXT NOT NULL CHECK (visit_type IN ('Scheduled', 'Surprise')),
    visit_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'Draft',
    observations TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    submitted_at TIMESTAMPTZ
)
"""

CREATE_CHECKLIST_TABLE = f"""
CREATE TABLE IF NOT EXISTS {CHECKLIST_TABLE} (
    item_id TEXT PRIMARY KEY,
    visit_id TEXT NOT NULL REFERENCES {VISIT_TABLE}(visit_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    finding TEXT NOT NULL,
    corrective_action TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('Completed', 'Partially Completed', 'Not Completed', 'Not Verified')
    ),
    observations TEXT NOT NULL DEFAULT '',
    suggested_by_ai BOOLEAN NOT NULL DEFAULT FALSE,
    inspector_verified BOOLEAN NOT NULL DEFAULT FALSE,
    completion_verified BOOLEAN NOT NULL DEFAULT FALSE
)
"""

CREATE_SUPERVISOR_REVIEWS_TABLE = f"""
CREATE TABLE IF NOT EXISTS {SUPERVISOR_REVIEWS_TABLE} (
    review_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES {CASE_TABLE}(case_id),
    visit_id TEXT NOT NULL REFERENCES {VISIT_TABLE}(visit_id),
    reviewed_by TEXT NOT NULL,
    review_notes TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approve', 'request_followup')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""

CREATE_OUTBOX_TABLE = f"""
CREATE TABLE IF NOT EXISTS {OUTBOX_TABLE} (
    event_id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT
)
"""

CREATE_PENDING_OUTBOX_INDEX = f"""
CREATE INDEX IF NOT EXISTS event_outbox_pending_idx
ON {OUTBOX_TABLE} (created_at)
WHERE published_at IS NULL
"""

CREATE_CONSUMER_EVENTS_TABLE = f"""
CREATE TABLE IF NOT EXISTS {CONSUMER_EVENTS_TABLE} (
    consumer_name TEXT NOT NULL,
    event_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (consumer_name, event_id)
)
"""


def initialize_lakebase() -> None:
    connection = connect_lakebase()
    try:
        connection.run(CREATE_CASE_TABLE)
        connection.run(
            f"ALTER TABLE {CASE_TABLE} ALTER COLUMN inspector DROP NOT NULL"
        )
        connection.run(
            f"ALTER TABLE {CASE_TABLE} ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ"
        )
        connection.run(
            f"""
            ALTER TABLE {CASE_TABLE}
            ADD COLUMN IF NOT EXISTS closure_reviewed_by TEXT
            """
        )
        connection.run(
            f"""
            ALTER TABLE {CASE_TABLE}
            ADD COLUMN IF NOT EXISTS closure_review_notes TEXT
            """
        )
        connection.run(
            f"""
            UPDATE {CASE_TABLE}
            SET status = CASE
                WHEN LOWER(status) = 'awaiting visit' AND inspector IS NULL THEN 'OPEN'
                WHEN LOWER(status) = 'awaiting visit' THEN 'ASSIGNED'
                WHEN LOWER(status) = 'partially complete' THEN 'AWAITING_FOLLOWUP'
                WHEN LOWER(status) = 'ready to close' THEN 'UNDER_REVIEW'
                WHEN LOWER(status) = 'closed' THEN 'CLOSED'
                ELSE status
            END
            WHERE status IN ('Awaiting Visit', 'Partially Complete', 'Ready to Close', 'Closed')
            """
        )
        connection.run(CREATE_CASE_CHECKLIST_TABLE)
        connection.run(CREATE_VISIT_TABLE)
        connection.run(
            f"ALTER TABLE {VISIT_TABLE} DROP CONSTRAINT IF EXISTS inspection_visits_status_check"
        )
        connection.run(
            f"""
            ALTER TABLE {VISIT_TABLE}
            ADD CONSTRAINT inspection_visits_status_check
            CHECK (status IN ('Draft', 'In Progress', 'Submitted'))
            """
        )
        connection.run(CREATE_CHECKLIST_TABLE)
        connection.run(
            f"""
            ALTER TABLE {CHECKLIST_TABLE}
            ADD COLUMN IF NOT EXISTS completion_verified BOOLEAN NOT NULL DEFAULT FALSE
            """
        )
        connection.run(CREATE_SUPERVISOR_REVIEWS_TABLE)
        connection.run(CREATE_OUTBOX_TABLE)
        connection.run(CREATE_PENDING_OUTBOX_INDEX)
        connection.run(CREATE_CONSUMER_EVENTS_TABLE)
    finally:
        connection.close()


def _enqueue_event(
    connection: Any,
    event_type: str,
    aggregate_id: str,
    data: dict[str, Any],
    topic: str | None = None,
) -> None:
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "aggregate_id": aggregate_id,
        "data": data,
    }
    connection.run(
        f"""
        INSERT INTO {OUTBOX_TABLE} (event_id, topic, aggregate_id, payload)
        VALUES (:event_id, :topic, :aggregate_id, CAST(:payload AS JSONB))
        """,
        event_id=event_id,
        topic=topic or TOPICS[event_type],
        aggregate_id=aggregate_id,
        payload=json.dumps(event),
    )


def verify_gold_tables() -> None:
    connection = connect_gold()
    try:
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {ESTABLISHMENT_TABLE} LIMIT 0")
            cursor.execute(f"SELECT * FROM {INSPECTION_TABLE} LIMIT 0")
    finally:
        connection.close()


def inspection_exists(inspection_id: int) -> bool:
    connection = connect_gold()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT 1 FROM {INSPECTION_TABLE} WHERE inspection_id = ? LIMIT 1",
                [inspection_id],
            )
            return cursor.fetchone() is not None
    finally:
        connection.close()


def _case_record(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "case_id": row[0],
        "inspection_id": int(row[1]),
        "status": row[2],
        "inspector": row[3],
        "due_date": row[4].isoformat(),
    }


def create_inspection_case(
    inspection_id: int,
    inspector: str | None,
    due_date: date,
    checklist: list[dict[str, Any]],
) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        rows = connection.run(
            f"""
            INSERT INTO {CASE_TABLE}
                (case_id, inspection_id, status, inspector, due_date)
            VALUES
                (:case_id, :inspection_id, 'OPEN', :inspector, :due_date)
            ON CONFLICT (inspection_id) DO NOTHING
            RETURNING case_id, inspection_id, status, inspector, due_date
            """,
            case_id=f"FG-{uuid4().hex[:8].upper()}",
            inspection_id=inspection_id,
            inspector=inspector,
            due_date=due_date,
        )
        if not rows:
            connection.run("ROLLBACK")
            return None
        case = _case_record(rows[0])
        _replace_case_checklist(connection, case["case_id"], checklist)
        _enqueue_event(connection, "case_created", case["case_id"], case)
        if inspector:
            _enqueue_event(
                connection,
                "case_assigned",
                case["case_id"],
                {
                    "case_id": case["case_id"],
                    "inspector": inspector,
                    "due_date": case["due_date"],
                },
            )
        connection.run("COMMIT")
        return case
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def _case_checklist_item(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "finding": row[0],
        "corrective_action": row[1],
        "suggested_by_ai": row[2],
        "inspector_verified": row[3],
    }


def _replace_case_checklist(
    connection: Any,
    case_id: str,
    checklist: list[dict[str, Any]],
) -> None:
    connection.run(
        f"DELETE FROM {CASE_CHECKLIST_TABLE} WHERE case_id = :case_id",
        case_id=case_id,
    )
    for position, item in enumerate(checklist):
        connection.run(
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
    connection = connect_lakebase()
    try:
        if not connection.run(
            f"SELECT 1 FROM {CASE_TABLE} WHERE case_id = :case_id",
            case_id=case_id,
        ):
            return None
        rows = connection.run(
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
        connection.close()


def update_case_checklist(
    case_id: str,
    checklist: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        if not connection.run(
            f"SELECT 1 FROM {CASE_TABLE} WHERE case_id = :case_id",
            case_id=case_id,
        ):
            connection.run("ROLLBACK")
            return None
        _replace_case_checklist(connection, case_id, checklist)
        rows = connection.run(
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
        connection.run("COMMIT")
        return result
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def read_case_followup_context(case_id: str) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        rows = connection.run(
            f"""
            SELECT inspection_id
            FROM {CASE_TABLE}
            WHERE case_id = :case_id AND LOWER(status) <> 'closed'
            """,
            case_id=case_id,
        )
        if not rows:
            return None

        latest_visit = connection.run(
            f"""
            SELECT visit_id
            FROM {VISIT_TABLE}
            WHERE case_id = :case_id AND status = 'Submitted'
            ORDER BY submitted_at DESC
            LIMIT 1
            """,
            case_id=case_id,
        )
        outstanding = []
        if latest_visit:
            outstanding = [
                {
                    "finding": row[0],
                    "corrective_action": row[1],
                    "status": row[2],
                    "observations": row[3],
                }
                for row in connection.run(
                    f"""
                    SELECT finding, corrective_action, status, observations
                    FROM {CHECKLIST_TABLE}
                    WHERE visit_id = :visit_id AND status <> 'Completed'
                    ORDER BY position
                    """,
                    visit_id=latest_visit[0][0],
                )
            ]
        return {
            "inspection_id": int(rows[0][0]),
            "outstanding_items": outstanding,
        }
    finally:
        connection.close()


def read_case_supervisor_review(case_id: str) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        rows = connection.run(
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
                            OR NOT item.completion_verified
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
        return _load_visit(connection, rows[0][0])
    finally:
        connection.close()


def record_supervisor_review(
    case_id: str,
    reviewed_by: str,
    review_notes: str,
    decision: str,
) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        case_rows = connection.run(
            f"""
            SELECT case_id, inspection_id, status, inspector, due_date
            FROM {CASE_TABLE}
            WHERE case_id = :case_id AND status = 'UNDER_REVIEW'
            FOR UPDATE
            """,
            case_id=case_id,
        )
        if not case_rows:
            connection.run("ROLLBACK")
            return None
        visit_rows = connection.run(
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
                            OR NOT item.completion_verified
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
            connection.run("ROLLBACK")
            return None

        review_id = f"FR-{uuid4().hex[:8].upper()}"
        visit_id = visit_rows[0][0]
        if connection.run(
            f"""
            SELECT review_id
            FROM {SUPERVISOR_REVIEWS_TABLE}
            WHERE case_id = :case_id AND visit_id = :visit_id
            """,
            case_id=case_id,
            visit_id=visit_id,
        ):
            connection.run("ROLLBACK")
            return None
        connection.run(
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
            connection,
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
        connection.run("COMMIT")
        return _case_record(case_rows[0])
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def update_case_assignment(
    case_id: str,
    inspector: str,
    due_date: date,
) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        rows = connection.run(
            f"""
            UPDATE {CASE_TABLE}
            SET inspector = :inspector, due_date = :due_date
            WHERE case_id = :case_id AND status IN ('OPEN', 'ASSIGNED')
            RETURNING case_id, inspection_id, status, inspector, due_date
            """,
            case_id=case_id,
            inspector=inspector,
            due_date=due_date,
        )
        if not rows:
            connection.run("ROLLBACK")
            return None
        case = _case_record(rows[0])
        _enqueue_event(
            connection,
            "case_assigned",
            case["case_id"],
            {
                "case_id": case["case_id"],
                "inspector": case["inspector"],
                "due_date": case["due_date"],
            },
        )
        connection.run("COMMIT")
        return case
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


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


def _load_visit(connection: Any, visit_id: str) -> dict[str, Any] | None:
    rows = connection.run(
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
            "completion_verified": row[7],
        }
        for row in connection.run(
            f"""
            SELECT item_id, finding, corrective_action, status,
                observations, suggested_by_ai, inspector_verified,
                completion_verified
            FROM {CHECKLIST_TABLE}
            WHERE visit_id = :visit_id
            ORDER BY position
            """,
            visit_id=visit_id,
        )
    ]
    return visit


def list_case_visits(case_id: str) -> list[dict[str, Any]] | None:
    connection = connect_lakebase()
    try:
        if not connection.run(
            f"SELECT 1 FROM {CASE_TABLE} WHERE case_id = :case_id",
            case_id=case_id,
        ):
            return None
        return [
            _visit_record(row)
            for row in connection.run(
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
        connection.close()


def read_visit(visit_id: str) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        return _load_visit(connection, visit_id)
    finally:
        connection.close()


def create_inspection_visit(
    case_id: str,
    visit_type: str,
    visit_date: date,
) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        if not connection.run(
            f"""
            SELECT case_id
            FROM {CASE_TABLE}
            WHERE case_id = :case_id
            FOR UPDATE
            """,
            case_id=case_id,
        ):
            connection.run("ROLLBACK")
            return None
        rows = connection.run(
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
            connection.run("ROLLBACK")
            return None
        visit_id = rows[0][0]
        connection.run(
            f"""
            INSERT INTO {CHECKLIST_TABLE} (
                item_id, visit_id, position, finding, corrective_action,
                status, observations, suggested_by_ai, inspector_verified,
                completion_verified
            )
            SELECT
                :item_prefix || position::TEXT, :visit_id, position,
                finding, corrective_action, 'Not Verified', '',
                suggested_by_ai, inspector_verified, FALSE
            FROM {CASE_CHECKLIST_TABLE}
            WHERE case_id = :case_id
            ORDER BY position
            """,
            item_prefix=f"FC-{uuid4().hex[:8].upper()}-",
            visit_id=visit_id,
            case_id=case_id,
        )
        visit = _load_visit(connection, visit_id)
        connection.run("COMMIT")
        return visit
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def start_inspection_visit(visit_id: str) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        rows = connection.run(
            f"""
            UPDATE {VISIT_TABLE} AS visit
            SET status = 'In Progress'
            FROM {CASE_TABLE} AS case_row
            WHERE visit.visit_id = :visit_id
                AND visit.case_id = case_row.case_id
                AND visit.status = 'Draft'
                AND case_row.status IN ('ASSIGNED', 'AWAITING_FOLLOWUP')
                AND case_row.inspector IS NOT NULL
            RETURNING visit.visit_id, visit.case_id, case_row.inspector
            """,
            visit_id=visit_id,
        )
        if not rows:
            connection.run("ROLLBACK")
            return None
        visit_id, case_id, inspector = rows[0]
        visit = _load_visit(connection, visit_id)
        if visit is None:
            raise RuntimeError(f"Could not reload started visit {visit_id}.")
        _enqueue_event(
            connection,
            "case_work_started",
            case_id,
            {
                "case_id": case_id,
                "visit_id": visit_id,
                "inspector": inspector,
            },
        )
        connection.run("COMMIT")
        return visit
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def save_inspection_visit(
    visit_id: str,
    observations: str,
    checklist: list[dict[str, Any]],
    submit: bool = False,
) -> dict[str, Any] | None:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        status_fields = "status = 'Submitted', submitted_at = NOW(), " if submit else ""
        status_condition = "status = 'In Progress'" if submit else "status IN ('Draft', 'In Progress')"
        rows = connection.run(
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
            connection.run("ROLLBACK")
            return None

        connection.run(
            f"DELETE FROM {CHECKLIST_TABLE} WHERE visit_id = :visit_id",
            visit_id=visit_id,
        )
        for position, item in enumerate(checklist):
            connection.run(
                f"""
                INSERT INTO {CHECKLIST_TABLE} (
                    item_id, visit_id, position, finding, corrective_action,
                    status, observations, suggested_by_ai, inspector_verified
                    , completion_verified
                )
                VALUES (
                    :item_id, :visit_id, :position, :finding,
                    :corrective_action, :status, :observations,
                    :suggested_by_ai, :inspector_verified, :completion_verified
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
                completion_verified=item["completion_verified"],
            )
        visit = _load_visit(connection, visit_id)
        if visit is None:
            raise RuntimeError(f"Could not reload saved visit {visit_id}.")
        if submit:
            _enqueue_event(
                connection,
                "inspection_visit_submitted",
                visit["visit_id"],
                visit,
            )
        connection.run("COMMIT")
        return visit
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def read_pending_outbox(limit: int = 100) -> list[tuple[Any, ...]]:
    connection = connect_lakebase()
    try:
        return connection.run(
            f"""
            SELECT event_id, topic, aggregate_id, payload
            FROM {OUTBOX_TABLE}
            WHERE published_at IS NULL
            ORDER BY created_at, event_id
            LIMIT :limit
            """,
            limit=limit,
        )
    finally:
        connection.close()


def record_outbox_deliveries(
    deliveries: list[tuple[str, str | None]],
) -> None:
    if not deliveries:
        return
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        for event_id, error in deliveries:
            connection.run(
                f"""
                UPDATE {OUTBOX_TABLE}
                SET attempts = attempts + 1,
                    published_at = CASE
                        WHEN CAST(:error AS TEXT) IS NULL THEN NOW()
                        ELSE published_at
                    END,
                    last_error = CAST(:error AS TEXT)
                WHERE event_id = :event_id AND published_at IS NULL
                """,
                event_id=event_id,
                error=error,
            )
        connection.run("COMMIT")
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def record_consumed_event(consumer_name: str, event: dict[str, Any]) -> bool:
    connection = connect_lakebase()
    try:
        rows = connection.run(
            f"""
            INSERT INTO {CONSUMER_EVENTS_TABLE}
                (consumer_name, event_id, event_type, payload)
            VALUES
                (:consumer_name, :event_id, :event_type, CAST(:payload AS JSONB))
            ON CONFLICT (consumer_name, event_id) DO NOTHING
            RETURNING event_id
            """,
            consumer_name=consumer_name,
            event_id=event["event_id"],
            event_type=event["event_type"],
            payload=json.dumps(event),
        )
        return bool(rows)
    finally:
        connection.close()


def process_workflow_event(event: dict[str, Any]) -> bool:
    connection = connect_lakebase()
    try:
        connection.run("BEGIN")
        inserted = connection.run(
            f"""
            INSERT INTO {CONSUMER_EVENTS_TABLE}
                (consumer_name, event_id, event_type, payload)
            VALUES
                ('workflow', :event_id, :event_type, CAST(:payload AS JSONB))
            ON CONFLICT (consumer_name, event_id) DO NOTHING
            RETURNING event_id
            """,
            event_id=event["event_id"],
            event_type=event["event_type"],
            payload=json.dumps(event),
        )
        if not inserted:
            connection.run("ROLLBACK")
            return False

        data = event["data"]
        case_id = event["aggregate_id"]
        case_rows = connection.run(
            f"""
            SELECT case_id, inspection_id, status, inspector
            FROM {CASE_TABLE}
            WHERE case_id = :case_id
            FOR UPDATE
            """,
            case_id=case_id,
        )
        reason = None
        if not case_rows or data.get("case_id") != case_id:
            reason = "Case does not exist or event case_id does not match."
        else:
            _, inspection_id, status, inspector = case_rows[0]
            event_type = event["event_type"]
            next_state = None
            visit_id = data.get("visit_id")

            if event_type == "case_created":
                event_inspection_id = data.get("inspection_id")
                if (
                    status != "OPEN"
                    or not isinstance(event_inspection_id, int)
                    or isinstance(event_inspection_id, bool)
                    or event_inspection_id != int(inspection_id)
                ):
                    reason = "Case creation does not match the persisted OPEN case."
                else:
                    next_state = "OPEN"
            elif event_type == "case_assigned":
                if (
                    status not in {"OPEN", "ASSIGNED"}
                    or not data.get("inspector")
                    or data.get("inspector") != inspector
                ):
                    reason = "Assignment does not match an assignable persisted case."
                else:
                    next_state = "ASSIGNED"
            elif event_type == "case_work_started":
                visit_rows = connection.run(
                    f"""
                    SELECT visit_id FROM {VISIT_TABLE}
                    WHERE visit_id = :visit_id AND case_id = :case_id
                        AND status = 'In Progress'
                    """,
                    visit_id=visit_id,
                    case_id=case_id,
                )
                if (
                    status not in {"ASSIGNED", "AWAITING_FOLLOWUP"}
                    or not inspector
                    or data.get("inspector") != inspector
                    or not visit_rows
                ):
                    reason = "Work start does not match an assigned case and active visit."
                else:
                    next_state = "IN_PROGRESS"
            elif event_type == "inspection_visit_submitted":
                visit_rows = connection.run(
                    f"""
                    SELECT visit_id FROM {VISIT_TABLE}
                    WHERE visit_id = :visit_id AND case_id = :case_id
                        AND status = 'Submitted'
                        AND visit_id = (
                            SELECT latest.visit_id
                            FROM {VISIT_TABLE} AS latest
                            WHERE latest.case_id = :case_id
                                AND latest.status = 'Submitted'
                            ORDER BY latest.submitted_at DESC, latest.created_at DESC
                            LIMIT 1
                        )
                    """,
                    visit_id=visit_id,
                    case_id=case_id,
                )
                items = connection.run(
                    f"""
                    SELECT status, completion_verified
                    FROM {CHECKLIST_TABLE}
                    WHERE visit_id = :visit_id
                    """,
                    visit_id=visit_id,
                )
                if status != "IN_PROGRESS" or not visit_rows or not items:
                    reason = "Submitted visit is not the active visit for an IN_PROGRESS case."
                else:
                    complete_and_verified = all(
                        item_status == "Completed" and verified
                        for item_status, verified in items
                    )
                    next_state = (
                        "UNDER_REVIEW"
                        if complete_and_verified
                        else "AWAITING_FOLLOWUP"
                    )
            elif event_type == "supervisor_reviewed":
                review_rows = connection.run(
                    f"""
                    SELECT review_id, visit_id, reviewed_by, decision, review_notes
                    FROM {SUPERVISOR_REVIEWS_TABLE}
                    WHERE review_id = :review_id AND case_id = :case_id
                    """,
                    review_id=data.get("review_id"),
                    case_id=case_id,
                )
                if (
                    status != "UNDER_REVIEW"
                    or not review_rows
                    or review_rows[0][1] != visit_id
                    or review_rows[0][2] != data.get("reviewed_by")
                    or review_rows[0][3] != data.get("decision")
                    or review_rows[0][4] != data.get("review_notes")
                ):
                    reason = "Supervisor decision does not match a pending review."
                elif data.get("decision") not in {"approve", "request_followup"}:
                    reason = "Unsupported supervisor decision."
                else:
                    review_readiness = connection.run(
                        f"""
                        SELECT review.visit_id
                        FROM {SUPERVISOR_REVIEWS_TABLE} AS review
                        JOIN {VISIT_TABLE} AS visit
                            ON visit.visit_id = review.visit_id
                        WHERE review.review_id = :review_id
                            AND visit.status = 'Submitted'
                            AND visit.visit_id = (
                                SELECT latest.visit_id
                                FROM {VISIT_TABLE} AS latest
                                WHERE latest.case_id = :case_id
                                    AND latest.status = 'Submitted'
                                ORDER BY latest.submitted_at DESC,
                                    latest.created_at DESC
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
                                        OR NOT item.completion_verified
                                    )
                            )
                            AND NOT EXISTS (
                                SELECT 1 FROM {VISIT_TABLE} AS active
                                WHERE active.case_id = :case_id
                                    AND active.status IN ('Draft', 'In Progress')
                            )
                        """,
                        review_id=data.get("review_id"),
                        case_id=case_id,
                    )
                    if not review_readiness:
                        reason = "Supervisor review no longer matches an eligible visit."
                    else:
                        next_state = (
                            "CLOSED"
                            if data["decision"] == "approve"
                            else "AWAITING_FOLLOWUP"
                        )
            else:
                reason = f"Unsupported workflow event type: {event_type}"

            if reason is None and next_state and event_type != "case_created":
                close_fields = ", closed_at = NOW()" if next_state == "CLOSED" else ""
                connection.run(
                    f"""
                    UPDATE {CASE_TABLE}
                    SET status = :status{close_fields}
                    WHERE case_id = :case_id
                    """,
                    status=next_state,
                    case_id=case_id,
                )
            if reason is None and event_type == "supervisor_reviewed":
                connection.run(
                    f"""
                    UPDATE {CASE_TABLE}
                    SET closure_reviewed_by = :reviewed_by,
                        closure_review_notes = :review_notes
                    WHERE case_id = :case_id
                    """,
                    reviewed_by=data["reviewed_by"],
                    review_notes=data["review_notes"],
                    case_id=case_id,
                )

        if reason is not None:
            _enqueue_event(
                connection,
                "workflow_event_rejected",
                case_id,
                {"source_event_id": event["event_id"], "reason": reason},
                topic=REJECTED_TOPIC,
            )
        else:
            _enqueue_event(
                connection,
                "case_state_changed",
                case_id,
                {
                    "case_id": case_id,
                    "inspection_id": int(inspection_id),
                    "state": next_state,
                    "source_event_id": event["event_id"],
                    "visit_id": data.get("visit_id"),
                },
                topic=STATE_TOPICS[next_state],
            )
        connection.run("COMMIT")
        return True
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def _read_cases() -> list[tuple[Any, ...]]:
    connection = connect_lakebase()
    try:
        return connection.run(
            f"""
            SELECT case_id, inspection_id, status, inspector, due_date
            FROM {CASE_TABLE}
            WHERE LOWER(status) <> 'closed'
            ORDER BY due_date, case_id
            """
        )
    finally:
        connection.close()


def _read_gold_inspections(
    inspection_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not inspection_ids:
        return {}

    placeholders = ", ".join("?" for _ in inspection_ids)
    query = f"""
    SELECT
        inspection.inspection_id,
        establishment.establishment_key,
        establishment.dba_name,
        establishment.aka_name,
        establishment.address,
        establishment.city,
        establishment.state,
        establishment.zip,
        inspection.risk_level,
        inspection.risk_label
    FROM {INSPECTION_TABLE} AS inspection
    JOIN {ESTABLISHMENT_TABLE} AS establishment
        ON establishment.establishment_key = inspection.establishment_key
    WHERE inspection.inspection_id IN ({placeholders})
    """

    connection = connect_gold()
    try:
        with connection.cursor() as cursor:
            cursor.execute(query, inspection_ids)
            columns = [column[0] for column in cursor.description]
            return {
                int(row[0]): dict(zip(columns, row))
                for row in cursor.fetchall()
            }
    finally:
        connection.close()


def _format_risk(label: str | None, level: int | None) -> str:
    normalized_label = (label or "").strip().casefold()
    if normalized_label in {"high", "medium", "low"}:
        return normalized_label.title()

    return {1: "High", 2: "Medium", 3: "Low"}.get(level, "Unknown")


def _format_due_date(value: date | datetime) -> str:
    return value.strftime("%b %d")


def _format_date_key(value: int | None) -> str | None:
    if value is None:
        return None
    return datetime.strptime(str(value), "%Y%m%d").date().isoformat()


def load_dashboard() -> dict[str, Any]:
    rows = _read_cases()
    inspection_ids = sorted({int(row[1]) for row in rows})
    inspections = _read_gold_inspections(inspection_ids)
    cases = []

    for case_id, inspection_id, status, inspector, due_date in rows:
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
            }
        )

    summary = {
        "open_cases": len(cases),
        "awaiting_visit": sum(
            case["status"] in {"OPEN", "ASSIGNED", "AWAITING_FOLLOWUP"}
            for case in cases
        ),
        "high_risk": sum(case["risk"] == "High" for case in cases),
    }
    return {"cases": cases, "summary": summary}


def search_gold_establishments(
    query: str,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    search_term = query.strip().lower()
    search_fields = [
        "establishment.dba_name",
        "establishment.aka_name",
        "establishment.license_no",
        "establishment.address",
        "establishment.city",
        "CAST(establishment.establishment_key AS STRING)",
    ]
    predicates = " OR ".join(
        f"instr(lower(COALESCE({field}, '')), ?) > 0"
        for field in search_fields
    )
    query_text = f"""
    WITH matching_establishments AS (
        SELECT
            establishment_key,
            license_no,
            dba_name,
            aka_name,
            facility_type,
            address,
            city,
            state,
            zip
        FROM {ESTABLISHMENT_TABLE} AS establishment
        WHERE {predicates}
    ),
    inspection_summary AS (
        SELECT
            inspection.establishment_key,
            inspection.date_key,
            inspection.risk_level,
            inspection.risk_label,
            inspection.result,
            COUNT(*) OVER (
                PARTITION BY inspection.establishment_key
            ) AS inspection_count,
            ROW_NUMBER() OVER (
                PARTITION BY inspection.establishment_key
                ORDER BY inspection.date_key DESC, inspection.inspection_id DESC
            ) AS row_number
        FROM {INSPECTION_TABLE} AS inspection
        JOIN matching_establishments AS establishment
            ON establishment.establishment_key = inspection.establishment_key
    )
    SELECT
        establishment.establishment_key,
        establishment.license_no,
        establishment.dba_name,
        establishment.aka_name,
        establishment.facility_type,
        establishment.address,
        establishment.city,
        establishment.state,
        establishment.zip,
        inspection.date_key,
        inspection.risk_level,
        inspection.risk_label,
        inspection.result,
        COALESCE(inspection.inspection_count, 0) AS inspection_count
    FROM matching_establishments AS establishment
    LEFT JOIN inspection_summary AS inspection
        ON inspection.establishment_key = establishment.establishment_key
        AND inspection.row_number = 1
    ORDER BY COALESCE(establishment.dba_name, establishment.aka_name),
        establishment.establishment_key
    LIMIT ? OFFSET ?
    """
    parameters = [search_term] * len(search_fields) + [limit + 1, offset]

    connection = connect_gold()
    try:
        with connection.cursor() as cursor:
            cursor.execute(query_text, parameters)
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        connection.close()

    has_more = len(rows) > limit
    establishments = []
    for row in rows[:limit]:
        name = row["dba_name"] or row["aka_name"]
        establishments.append(
            {
                "establishment_key": str(row["establishment_key"]),
                "license_no": (
                    str(row["license_no"])
                    if row["license_no"] is not None
                    else None
                ),
                "name": name or f"Establishment {row['establishment_key']}",
                "facility_type": row["facility_type"],
                "address": ", ".join(
                    str(part).strip()
                    for part in (
                        row["address"],
                        row["city"],
                        row["state"],
                        row["zip"],
                    )
                    if part
                ),
                "last_inspection_date": _format_date_key(row["date_key"]),
                "risk": _format_risk(row["risk_label"], row["risk_level"]),
                "latest_result": row["result"],
                "inspection_count": int(row["inspection_count"]),
            }
        )

    return {"establishments": establishments, "has_more": has_more}


def read_establishment_inspections(establishment_key: int) -> list[dict[str, Any]]:
    gold_connection = connect_gold()
    try:
        with gold_connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    inspection.inspection_id,
                    inspection.date_key,
                    inspection.inspection_type,
                    inspection.risk_level,
                    inspection.risk_label,
                    inspection.result,
                    inspection.violation_count,
                    inspection.critical_count
                FROM {INSPECTION_TABLE} AS inspection
                WHERE inspection.establishment_key = ?
                ORDER BY inspection.date_key DESC, inspection.inspection_id DESC
                """,
                [establishment_key],
            )
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        gold_connection.close()

    case_links: dict[int, tuple[str | None, str | None]] = {}
    if rows:
        parameters = {
            f"inspection_id_{index}": int(row["inspection_id"])
            for index, row in enumerate(rows)
        }
        placeholders = ", ".join(
            f":{name}" for name in parameters
        )
        lakebase_connection = connect_lakebase()
        try:
            case_rows = lakebase_connection.run(
                f"""
                SELECT inspection_id, case_id, status
                FROM {CASE_TABLE}
                WHERE inspection_id IN ({placeholders})
                """,
                **parameters,
            )
            case_links = {
                int(inspection_id): (case_id, status)
                for inspection_id, case_id, status in case_rows
            }
        finally:
            lakebase_connection.close()

    inspections = []
    for row in rows:
        case_id, case_status = case_links.get(
            int(row["inspection_id"]),
            (None, None),
        )
        inspections.append(
            {
                "inspection_id": int(row["inspection_id"]),
                "date": _format_date_key(row["date_key"]),
                "inspection_type": row["inspection_type"],
                "risk": _format_risk(row["risk_label"], row["risk_level"]),
                "result": row["result"],
                "violation_count": row["violation_count"] or 0,
                "critical_count": row["critical_count"] or 0,
                "case_id": case_id,
                "case_status": case_status,
            }
        )
    return inspections


def read_inspection_violations(
    inspection_id: int,
) -> list[dict[str, Any]] | None:
    connection = connect_gold()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    inspection.inspection_id,
                    violation.violation_code,
                    dimension.violation_description,
                    violation.violation_comments,
                    CASE
                        WHEN LOWER(COALESCE(violation.violation_comments, ''))
                            LIKE '%priority foundation%' THEN 'serious'
                        WHEN LOWER(COALESCE(violation.violation_comments, ''))
                            LIKE '%priority%' THEN 'critical'
                        ELSE 'minor'
                    END AS violation_tier,
                    violation.is_repeat_violation
                FROM {INSPECTION_TABLE} AS inspection
                LEFT JOIN {INSPECTION_VIOLATION_TABLE} AS violation
                    ON violation.inspection_id = inspection.inspection_id
                LEFT JOIN {VIOLATION_TABLE} AS dimension
                    ON dimension.violation_code = violation.violation_code
                WHERE inspection.inspection_id = ?
                ORDER BY violation.violation_seq
                """,
                [inspection_id],
            )
            rows = cursor.fetchall()
    finally:
        connection.close()

    if not rows:
        return None
    return [
        {
            "code": int(row[1]),
            "description": row[2] or "",
            "comments": row[3] or "",
            "tier": row[4],
            "repeat": bool(row[5]),
        }
        for row in rows
        if row[1] is not None
    ]
