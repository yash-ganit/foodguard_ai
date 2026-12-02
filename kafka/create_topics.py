import logging

from confluent_kafka.admin import AdminClient, NewTopic

from kafka.config import (
    BOOTSTRAP_SERVERS,
    REJECTED_TOPIC,
    STATE_TOPICS,
    TOPICS,
)

logger = logging.getLogger(__name__)


def main() -> None:
    from logging_config import configure_logging

    configure_logging()
    logger.info("Checking required Kafka topics")
    admin = AdminClient({"bootstrap.servers": BOOTSTRAP_SERVERS})
    existing = admin.list_topics(timeout=10).topics
    missing = [
        NewTopic(name, num_partitions=1, replication_factor=1)
        for name in set(TOPICS.values())
        | set(STATE_TOPICS.values())
        | {REJECTED_TOPIC}
        if name not in existing
    ]
    if not missing:
        logger.info("All FoodGuard topics already exist")
        return

    for topic, future in admin.create_topics(missing).items():
        future.result()
        logger.info("Created Kafka topic=%s", topic)


if __name__ == "__main__":
    main()
