from kafka.config import TOPICS
from kafka.consumers._shared import run_consumer


def main() -> None:
    run_consumer("ai", [TOPICS["inspection_visit_submitted"]])


if __name__ == "__main__":
    main()