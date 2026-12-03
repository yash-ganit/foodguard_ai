"""Transactional outbox enqueue and delivery bookkeeping."""

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from kafka.config import TOPICS

from . import connection
from .connection import OUTBOX_TABLE

logger = logging.getLogger(__name__)


def _enqueue_event(
    connection_: Any,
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
    connection_.run(
        f"""
        INSERT INTO {OUTBOX_TABLE} (event_id, topic, aggregate_id, payload)
        VALUES (:event_id, :topic, :aggregate_id, CAST(:payload AS JSONB))
        """,
        event_id=event_id,
        topic=topic or TOPICS[event_type],
        aggregate_id=aggregate_id,
        payload=json.dumps(event),
    )


def read_pending_outbox(limit: int = 100) -> list[tuple[Any, ...]]:
    lakebase = connection.connect_lakebase()
    try:
        events = lakebase.run(
            f"""
            SELECT event_id, topic, aggregate_id, payload
            FROM {OUTBOX_TABLE}
            WHERE published_at IS NULL
            ORDER BY outbox_sequence
            LIMIT :limit
            """,
            limit=limit,
        )
        logger.debug("Loaded pending outbox events count=%d", len(events))
        return events
    finally:
        lakebase.close()


def record_outbox_deliveries(
    deliveries: list[tuple[str, str | None]],
) -> None:
    if not deliveries:
        return
    lakebase = connection.connect_lakebase()
    try:
        lakebase.run("BEGIN")
        for event_id, error in deliveries:
            lakebase.run(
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
        lakebase.run("COMMIT")
    except Exception:
        lakebase.run("ROLLBACK")
        raise
    finally:
        lakebase.close()
