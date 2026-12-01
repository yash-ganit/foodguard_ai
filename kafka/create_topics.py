from confluent_kafka.admin import AdminClient, NewTopic

from kafka.config import (
    BOOTSTRAP_SERVERS,
    REJECTED_TOPIC,
    STATE_TOPICS,
    TOPICS,
)


def main() -> None:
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
        print("All FoodGuard topics already exist.")
        return

    for topic, future in admin.create_topics(missing).items():
        future.result()
        print(f"Created topic {topic}")


if __name__ == "__main__":
    main()
