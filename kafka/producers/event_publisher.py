import json
import logging
import time
from typing import Any, Callable

from kafka.config import BOOTSTRAP_SERVERS

logger = logging.getLogger(__name__)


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
    logger.debug("Publishing pending outbox events count=%d", len(events))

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
            logger.error("Kafka delivery failed event_id=%s error=%s", event_id, error)
    if remaining:
        raise TimeoutError(f"Kafka did not acknowledge {remaining} event(s).")
    published = sum(error is None for _, error in deliveries)
    if published:
        logger.info("Published outbox events count=%d", published)
    return published


def main() -> None:
    from confluent_kafka import Producer

    from logging_config import configure_logging

    configure_logging()
    logger.info("Starting outbox publisher bootstrap_servers=%s", BOOTSTRAP_SERVERS)
    producer = Producer(
        {
            "bootstrap.servers": BOOTSTRAP_SERVERS,
            "enable.idempotence": True,
            "acks": "all",
            "message.timeout.ms": 10000,
        }
    )
    while True:
        try:
            if not publish_pending(producer):
                time.sleep(2)
        except Exception:
            logger.exception("Outbox publisher failed")
            raise


if __name__ == "__main__":
    main()