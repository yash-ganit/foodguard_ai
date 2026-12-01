from kafka.config import WORKFLOW_INPUT_TOPICS
from kafka.consumers._shared import run_consumer


def main() -> None:
    run_consumer("notification", list(WORKFLOW_INPUT_TOPICS))


if __name__ == "__main__":
    main()