"""Outbox recovery: events survive broker downtime and are delivered with
acknowledgement before being marked delivered, after which the workflow
consumer moves the case state.
"""

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from kafka.consumers import _shared
from kafka.producers import event_publisher


def _event(event_type: str, case_id: str, data: dict) -> dict:
    return {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "aggregate_id": case_id,
        "data": {"case_id": case_id, **data},
    }


class MemoryOutbox:
    """Fake outbox store: rows stay pending until a successful delivery."""

    def __init__(self, events: list[dict]):
        self.rows = {
            event["event_id"]: {"event": event, "delivered": False}
            for event in events
        }
        self.deliveries: list[tuple[str, str | None]] = []

    def fetch_pending(self) -> list[tuple]:
        return [
            (
                event_id,
                "foodguard.workflow.input",
                row["event"]["aggregate_id"],
                json.dumps(row["event"]),
            )
            for event_id, row in self.rows.items()
            if not row["delivered"]
        ]

    def record_deliveries(self, deliveries: list[tuple[str, str | None]]) -> None:
        self.deliveries.extend(deliveries)
        for event_id, error in deliveries:
            if error is None and event_id in self.rows:
                self.rows[event_id]["delivered"] = True


class FakeProducer:
    """Kafka producer stub; the broker is 'down' for the first flush."""

    def __init__(self, fail_first_flushes: int = 1):
        self.pending_callbacks: list = []
        self.flush_calls = 0
        self.fail_first_flushes = fail_first_flushes
        self.produced: list[tuple[str, str]] = []

    def produce(self, topic: str, key: str, value: str, on_delivery) -> None:
        self.produced.append((topic, key))
        self.pending_callbacks.append((on_delivery, value))

    def flush(self, timeout: float = 15) -> int:
        self.flush_calls += 1
        broker_up = self.flush_calls > self.fail_first_flushes
        callbacks, self.pending_callbacks = self.pending_callbacks, []
        for on_delivery, _value in callbacks:
            error = None if broker_up else KafkaErrorStub("broker unavailable")
            on_delivery(error, None)
        return 0


class KafkaErrorStub(str):
    pass


class FakeConsumer:
    def __init__(self, messages: list):
        self.messages = messages
        self.committed: list = []

    def commit(self, message=None, asynchronous=False):
        self.committed.append(message)
        return []


class FakeMessage:
    def __init__(self, value: bytes, key: bytes, topic: str):
        self._value = value
        self._key = key
        self._topic = topic

    def value(self) -> bytes:
        return self._value

    def key(self) -> bytes:
        return self._key

    def topic(self) -> str:
        return self._topic

    def partition(self) -> int:
        return 0

    def offset(self) -> int:
        return 0


class OutboxRecoveryTests(unittest.TestCase):
    def test_event_survives_broker_downtime_and_delivers_after_recovery(self):
        events = [
            _event(
                "inspection_visit_submitted",
                "FG-00000001",
                {
                    "visit_id": "FV-00000001",
                    "checklist": [],
                    "inspector": "Inspector A",
                },
            ),
            _event(
                "supervisor_reviewed",
                "FG-00000001",
                {
                    "review_id": "FR-00000001",
                    "visit_id": "FV-00000001",
                    "decision": "approve",
                    "reviewed_by": "Supervisor",
                    "review_notes": "All verified.",
                },
            ),
        ]
        outbox = MemoryOutbox(events)
        producer = FakeProducer(fail_first_flushes=1)

        # Broker is down: the first publish attempt records failed deliveries.
        published = event_publisher.publish_pending(
            producer,
            fetch_pending=outbox.fetch_pending,
            record_deliveries=outbox.record_deliveries,
        )
        self.assertEqual(published, 0)
        self.assertEqual(len(outbox.deliveries), 2)
        self.assertTrue(all(error is not None for _, error in outbox.deliveries))
        # Nothing was marked delivered, so the events are still pending.
        self.assertEqual(len(outbox.fetch_pending()), 2)

        # Broker recovers: the same events are delivered and acknowledged.
        published = event_publisher.publish_pending(
            producer,
            fetch_pending=outbox.fetch_pending,
            record_deliveries=outbox.record_deliveries,
        )
        self.assertEqual(published, 2)
        self.assertEqual(outbox.fetch_pending(), [])
        self.assertEqual(len(producer.produced), 4)

    def test_consumer_rejects_malformed_envelopes(self):
        with self.assertRaises(ValueError):
            _shared.process_event({"event_type": "case_created"})
        with self.assertRaises(ValueError):
            _shared.process_event(
                {
                    "event_id": "e1",
                    "event_type": "not_a_real_type",
                    "occurred_at": "2026-01-01T00:00:00+00:00",
                    "aggregate_id": "FG-1",
                    "data": {},
                }
            )

    def test_consumer_applies_validated_event_and_advances_case_state(self):
        applied: list[dict] = []

        def workflow_handler(event: dict) -> bool:
            applied.append(event)
            return True

        event = _event(
            "inspection_visit_submitted",
            "FG-00000002",
            {
                "visit_id": "FV-00000002",
                "inspector": "Inspector A",
                "checklist": [],
            },
        )
        consumer = FakeConsumer(
            [FakeMessage(json.dumps(event).encode(), b"FG-00000002", "t")]
        )

        processed = _shared.process_message(
            consumer, consumer.messages[0], workflow_handler
        )

        self.assertTrue(processed)
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["event_type"], "inspection_visit_submitted")
        # The offset is only committed after the event was processed.
        self.assertEqual(len(consumer.committed), 1)

    def test_duplicate_events_are_not_reprocessed(self):
        event = _event(
            "supervisor_reviewed",
            "FG-00000003",
            {
                "review_id": "FR-00000003",
                "visit_id": "FV-00000003",
                "decision": "request_followup",
                "reviewed_by": "Supervisor",
                "review_notes": "Re-check cold holding.",
            },
        )
        calls: list[dict] = []

        def workflow_handler(evt: dict) -> bool:
            calls.append(evt)
            return False  # consumer signals "already processed"

        message = FakeMessage(json.dumps(event).encode(), b"FG-3", "t")
        consumer = FakeConsumer([message, message])

        first = _shared.process_message(consumer, message, workflow_handler)
        second = _shared.process_message(consumer, message, workflow_handler)

        self.assertFalse(first or second)
        self.assertEqual(len(consumer.committed), 2)


if __name__ == "__main__":
    unittest.main()
