import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / "backend" / "foodguard_apis" / ".env")

BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")

TOPICS = {
    "case_created": "foodguard.case_created",
    "case_assigned": "foodguard.case_assigned",
    "case_work_started": "foodguard.case_work_started",
    "inspection_visit_submitted": "foodguard.inspection_visit_submitted",
    "supervisor_reviewed": "foodguard.supervisor_reviewed",
}

WORKFLOW_INPUT_EVENT_TYPES = tuple(TOPICS)
WORKFLOW_INPUT_TOPICS = tuple(TOPICS.values())

STATE_TOPICS = {
    "OPEN": "foodguard.case.open",
    "ASSIGNED": "foodguard.case.assigned",
    "IN_PROGRESS": "foodguard.case.in_progress",
    "AWAITING_FOLLOWUP": "foodguard.case.awaiting_followup",
    "UNDER_REVIEW": "foodguard.case.under_review",
    "CLOSED": "foodguard.case.closed",
}
REJECTED_TOPIC = "foodguard.workflow.rejected"
