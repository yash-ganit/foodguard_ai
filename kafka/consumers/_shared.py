import json
import logging
from typing import Any, Callable

from kafka.config import BOOTSTRAP_SERVERS, WORKFLOW_INPUT_EVENT_TYPES

logger = logging.getLogger(__name__)


def process_event(
    event: dict[str, Any],
    workflow_handler: Callable[[dict[str, Any]], bool] | None = None,
) -> bool:
    required = {"event_id", "event_type", "occurred_at", "aggregate_id", "data"}
    if not required.issubset(event):
        raise ValueError("Event is missing required envelope fields.")
    if event["event_type"] not in WORKFLOW_INPUT_EVENT_TYPES:
        raise ValueError(f"Unsupported event type: {event['event_type']}")
    if not isinstance(event["data"], dict):
        raise ValueError("Event data must be an object.")

    if workflow_handler is None:
        from repositories import process_workflow_event

        workflow_handler = process_workflow_event
    return workflow_handler(event)


def process_message(
    consumer: Any,
    message: Any,
    workflow_handler: Callable[[dict[str, Any]], bool] | None = None,
) -> bool:
    event = json.loads(message.value())
    processed = process_event(event, workflow_handler)
    committed = consumer.commit(message=message, asynchronous=False)
    if committed and any(getattr(partition, "error", None) for partition in committed):
        raise RuntimeError("Kafka failed to commit the processed event offset.")
    return processed


def run_consumer(topics: list[str]) -> None:
    from confluent_kafka import Consumer, KafkaError

    from logging_config import configure_logging

    configure_logging()
    consumer = Consumer(
        {
            "bootstrap.servers": BOOTSTRAP_SERVERS,
            "group.id": "foodguard-workflow",
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    consumer.subscribe(topics)
    logger.info(
        "Started workflow consumer bootstrap_servers=%s topics=%s",
        BOOTSTRAP_SERVERS,
        ",".join(topics),
    )
    try:
        while True:
            message = consumer.poll(1)
            if message is None:
                continue
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise RuntimeError(f"Kafka consumer error: {message.error()}")

            try:
                processed = process_message(consumer, message)
            except Exception:
                logger.exception(
                    "Failed processing workflow message topic=%s partition=%s offset=%s",
                    message.topic(),
                    message.partition(),
                    message.offset(),
                )
                raise
            outcome = "processed" if processed else "already processed"
            logger.info(
                "Workflow event %s event_id=%s topic=%s",
                outcome,
                message.key(),
                message.topic(),
            )
    finally:
        consumer.close()
        logger.info("Workflow consumer stopped")
