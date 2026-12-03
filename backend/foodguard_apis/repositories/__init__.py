"""Repository package: all Lakebase and Gold data access.

The public names re-exported here keep ``from repositories import X`` working
for the app, the Kafka producer/consumer, and the tests.
"""

from .analytics import load_analytics
from .cases import (
    create_inspection_case,
    list_known_people,
    read_open_case_establishment_key,
    update_case_assignment,
)
from .checklists import (
    _replace_case_checklist,
    read_case_checklist,
    update_case_checklist,
)
from .connection import (
    CASE_CHECKLIST_TABLE,
    CASE_TABLE,
    CHECKLIST_TABLE,
    CONSUMER_EVENTS_TABLE,
    ESTABLISHMENT_TABLE,
    INSPECTION_TABLE,
    INSPECTION_VIOLATION_TABLE,
    OUTBOX_TABLE,
    SUPERVISOR_REVIEWS_TABLE,
    VIOLATION_TABLE,
    VISIT_TABLE,
    connect_gold,
    connect_lakebase,
    create_workspace_client,
    initialize_lakebase,
)
from .dashboard import load_dashboard
from .establishments import (
    establishment_key_for_inspection,
    inspection_exists,
    list_facility_types,
    read_establishment_checklist_context,
    read_establishment_inspections,
    read_gold_inspections,
    read_inspection_violations,
    read_similar_establishment_context,
    search_gold_establishments,
    verify_gold_tables,
)
from .outbox import _enqueue_event, read_pending_outbox, record_outbox_deliveries
from .reviews import read_case_supervisor_review, record_supervisor_review
from .visits import (
    create_inspection_visit,
    list_case_visits,
    read_visit,
    save_inspection_visit,
    start_inspection_visit,
)
from .workflow import process_workflow_event

__all__ = [
    "CASE_CHECKLIST_TABLE",
    "CASE_TABLE",
    "CHECKLIST_TABLE",
    "CONSUMER_EVENTS_TABLE",
    "ESTABLISHMENT_TABLE",
    "INSPECTION_TABLE",
    "INSPECTION_VIOLATION_TABLE",
    "OUTBOX_TABLE",
    "SUPERVISOR_REVIEWS_TABLE",
    "VIOLATION_TABLE",
    "VISIT_TABLE",
    "connect_gold",
    "connect_lakebase",
    "create_workspace_client",
    "initialize_lakebase",
    "_enqueue_event",
    "read_pending_outbox",
    "record_outbox_deliveries",
    "_replace_case_checklist",
    "read_case_checklist",
    "update_case_checklist",
    "create_inspection_case",
    "list_known_people",
    "read_open_case_establishment_key",
    "update_case_assignment",
    "create_inspection_visit",
    "list_case_visits",
    "read_visit",
    "save_inspection_visit",
    "start_inspection_visit",
    "read_case_supervisor_review",
    "record_supervisor_review",
    "process_workflow_event",
    "establishment_key_for_inspection",
    "inspection_exists",
    "list_facility_types",
    "read_establishment_checklist_context",
    "read_establishment_inspections",
    "read_gold_inspections",
    "read_inspection_violations",
    "read_similar_establishment_context",
    "search_gold_establishments",
    "verify_gold_tables",
    "load_dashboard",
    "load_analytics",
]
