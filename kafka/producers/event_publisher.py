import json
import sys
import time
from typing import Any, Callable

from kafka.config import BOOTSTRAP_SERVERS


def publish_pending(
    producer: Any,
    fetch_pending: Callable[[], list[tuple[Any, ...]]] | None = None,
    record_deliveries: Callable[[list[tuple[str, str | None]]], None] | None = None,
) -> int:
    if fetch_pending is None or record_deliveries is None:
        from repositories import read_pending_outbox, record_outbox_deliveries

        fetch_pending = fetch_pending or read_pending_outbox
        record_deliveries = record_deliveries or record_outbox_deliveries

    events = fetch_pending()
    if not events:
        return 0

    deliveries: list[tuple[str, str | None]] = []
    for event_id, topic, aggregate_id, payload in events:
        value = json.dumps(json.loads(payload) if isinstance(payload, str) else payload)
        producer.produce(
            topic,
            key=aggregate_id,
            value=value,
            on_delivery=lambda error, _, event_id=event_id: deliveries.append(
                (event_id, str(error) if error else None)
            ),
        )

    remaining = producer.flush(timeout=15)
    if deliveries:
        record_deliveries(deliveries)
    for event_id, error in deliveries:
        if error:
            print(f"Kafka delivery failed for event {event_id}: {error}", file=sys.stderr)
    if remaining:
        raise TimeoutError(f"Kafka did not acknowledge {remaining} event(s).")
    return sum(error is None for _, error in deliveries)


def main() -> None:
    from confluent_kafka import Producer

    producer = Producer(
        {
            "bootstrap.servers": BOOTSTRAP_SERVERS,
            "enable.idempotence": True,
            "acks": "all",
            "message.timeout.ms": 10000,
        }
    )
    while True:
        if not publish_pending(producer):
            time.sleep(2)


if __name__ == "__main__":
    main()