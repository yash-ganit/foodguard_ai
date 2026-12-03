"""Workflow consumer event application with full state validation."""

import json
import logging
from typing import Any

from kafka.config import REJECTED_TOPIC, STATE_TOPICS

from . import connection
from .connection import (
    CASE_TABLE,
    CHECKLIST_TABLE,
    CONSUMER_EVENTS_TABLE,
    SUPERVISOR_REVIEWS_TABLE,
    VISIT_TABLE,
)
from .outbox import _enqueue_event

logger = logging.getLogger(__name__)


def process_workflow_event(event: dict[str, Any]) -> bool:
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        inserted = lakebase.run(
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
            lakebase.run("ROLLBACK")
            logger.debug(
                "Ignoring duplicate workflow event event_id=%s",
                event["event_id"],
            )
            return False

        data = event["data"]
        case_id = event["aggregate_id"]
        case_rows = lakebase.run(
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
                visit_rows = lakebase.run(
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
                visit_rows = lakebase.run(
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
                items = lakebase.run(
                    f"""
                    SELECT status, verified_by, verified_at
                    FROM {CHECKLIST_TABLE}
                    WHERE visit_id = :visit_id
                    """,
                    visit_id=visit_id,
                )
                if status != "IN_PROGRESS" or not visit_rows or not items:
                    reason = "Submitted visit is not the active visit for an IN_PROGRESS case."
                else:
                    complete_and_verified = all(
                        item_status == "Completed"
                        and inspector
                        and verified_by == inspector
                        and verified_at is not None
                        for item_status, verified_by, verified_at in items
                    )
                    next_state = (
                        "UNDER_REVIEW"
                        if complete_and_verified
                        else "AWAITING_FOLLOWUP"
                    )
            elif event_type == "supervisor_reviewed":
                review_rows = lakebase.run(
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
                    review_readiness = lakebase.run(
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
                                        OR NULLIF(BTRIM(item.verified_by), '') IS NULL
                                        OR item.verified_at IS NULL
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
                lakebase.run(
                    f"""
                    UPDATE {CASE_TABLE}
                    SET status = :status{close_fields}
                    WHERE case_id = :case_id
                    """,
                    status=next_state,
                    case_id=case_id,
                )
            if reason is None and event_type == "supervisor_reviewed":
                lakebase.run(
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
            logger.warning(
                "Rejected workflow event event_id=%s case_id=%s reason=%s",
                event["event_id"],
                case_id,
                reason,
            )
            _enqueue_event(
                lakebase,
                "workflow_event_rejected",
                case_id,
                {"source_event_id": event["event_id"], "reason": reason},
                topic=REJECTED_TOPIC,
            )
        else:
            logger.info(
                "Applied workflow event event_id=%s case_id=%s state=%s",
                event["event_id"],
                case_id,
                next_state,
            )
            _enqueue_event(
                lakebase,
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
        lakebase.run("COMMIT")
        return True
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()
