import json
from typing import Any, Callable

from kafka.config import BOOTSTRAP_SERVERS, TOPICS, WORKFLOW_INPUT_EVENT_TYPES


def process_event(
    consumer_name: str,
    event: dict[str, Any],
    record_event: Callable[[str, dict[str, Any]], bool] | None = None,
    workflow_handler: Callable[[dict[str, Any]], bool] | None = None,
) -> bool:
    required = {"event_id", "event_type", "occurred_at", "aggregate_id", "data"}
    if not required.issubset(event):
        raise ValueError("Event is missing required envelope fields.")
    if event["event_type"] not in WORKFLOW_INPUT_EVENT_TYPES:
        raise ValueError(f"Unsupported event type: {event['event_type']}")
    if not isinstance(event["data"], dict):
        raise ValueError("Event data must be an object.")

    if consumer_name == "workflow":
        if workflow_handler is None:
            from repositories import process_workflow_event

            workflow_handler = process_workflow_event
        return workflow_handler(event)

    if record_event is None:
        from repositories import record_consumed_event

        record_event = record_consumed_event
    return record_event(consumer_name, event)


def process_message(
    consumer: Any,
    message: Any,
    consumer_name: str,
    record_event: Callable[[str, dict[str, Any]], bool] | None = None,
    workflow_handler: Callable[[dict[str, Any]], bool] | None = None,
) -> bool:
    event = json.loads(message.value())
    processed = process_event(
        consumer_name,
        event,
        record_event,
        workflow_handler,
    )
    committed = consumer.commit(message=message, asynchronous=False)
    if committed and any(getattr(partition, "error", None) for partition in committed):
        raise RuntimeError("Kafka failed to commit the processed event offset.")
    return processed


def run_consumer(consumer_name: str, topics: list[str]) -> None:
    from confluent_kafka import Consumer, KafkaError

    consumer = Consumer(
        {
            "bootstrap.servers": BOOTSTRAP_SERVERS,
            "group.id": f"foodguard-{consumer_name}",
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    consumer.subscribe(topics)
    try:
        while True:
            message = consumer.poll(1)
            if message is None:
                continue
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise RuntimeError(f"Kafka consumer error: {message.error()}")

            processed = process_message(consumer, message, consumer_name)
            outcome = "processed" if processed else "already processed"
            print(f"{consumer_name} {outcome} event {message.key()!r}")
    finally:
        consumer.close()
