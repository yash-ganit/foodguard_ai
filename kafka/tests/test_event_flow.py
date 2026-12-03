import json
import sys
import types
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend" / "foodguard_apis"))

connections_stub = types.ModuleType("connections")
connections_stub.connect_gold = lambda: None
connections_stub.connect_lakebase = lambda: None
sys.modules.setdefault("connections", connections_stub)
dotenv_stub = types.ModuleType("dotenv")
dotenv_stub.load_dotenv = lambda *_args, **_kwargs: None
sys.modules.setdefault("dotenv", dotenv_stub)

import repositories

from kafka.config import REJECTED_TOPIC, STATE_TOPICS, TOPICS
from kafka.consumers._shared import process_event, process_message
from kafka.create_topics import main as create_topics
from kafka.producers.event_publisher import publish_pending


class FakeProducer:
    def __init__(self, delivery_error=None):
        self.delivery_error = delivery_error
        self.messages = []

    def produce(self, topic, key, value, on_delivery):
        self.messages.append((topic, key, value, on_delivery))

    def flush(self, timeout):
        for _, _, _, callback in self.messages:
            callback(self.delivery_error, None)
        return 0


class FakeConsumer:
    def __init__(self, fail_commit=False):
        self.commits = 0
        self.fail_commit = fail_commit

    def commit(self, **_kwargs):
        self.commits += 1
        if self.fail_commit:
            return [types.SimpleNamespace(error=RuntimeError("broker unavailable"))]
        return []


class FakeMessage:
    def __init__(self, event):
        self.event = event

    def value(self):
        return json.dumps(self.event).encode()


class FakeLakebase:
    def __init__(
        self,
        fail_outbox=False,
        submitted=False,
        new_consumer_event=True,
        case_status="OPEN",
        completion_items=None,
        review_decision="approve",
        review_notes="Reviewed.",
    ):
        self.fail_outbox = fail_outbox
        self.submitted = submitted
        self.new_consumer_event = new_consumer_event
        self.case_status = case_status
        verified_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.completion_items = completion_items or [
            ("Completed", "Inspector A", verified_at)
        ]
        self.review_decision = review_decision
        self.review_notes = review_notes
        self.calls = []

    def run(self, query, **parameters):
        self.calls.append((query, parameters))
        if "INSERT INTO public.consumer_event_log" in query:
            return [("stable-event-id",)] if self.new_consumer_event else []
        if "SELECT case_id, inspection_id, status, inspector" in query:
            row = ("FG-CASE", 42, self.case_status, "Inspector A")
            if "FOR UPDATE" in query and "due_date" in query:
                return [row + (date(2026, 12, 15),)]
            return [row]
        if "FOR UPDATE" in query:
            return [("FG-CASE",)]
        if "INSERT INTO public.inspection_cases" in query:
            return [("FG-CASE", 42, "OPEN", "Inspector A", date(2026, 12, 15))]
        if (
            "UPDATE public.inspection_cases AS case_row" in query
            and "closure_reviewed_by" in query
        ):
            return [
                (
                    "FG-CASE",
                    42,
                    "Closed",
                    "Inspector A",
                    date(2026, 12, 15),
                    datetime(2026, 12, 15, tzinfo=timezone.utc),
                )
            ]
        if "UPDATE public.inspection_cases" in query and "RETURNING" in query:
            return [("FG-CASE", 42, "OPEN", "Inspector B", date(2026, 12, 16))]
        if "UPDATE public.inspection_cases" in query:
            return []
        if "SELECT case_row.inspector" in query:
            return [("Inspector A",)]
        if "SELECT visit.visit_id" in query:
            return [("FV-VISIT",)]
        if "SELECT visit_id FROM public.inspection_visits" in query:
            return [("FV-VISIT",)]
        if "SELECT status, verified_by, verified_at" in query:
            return self.completion_items
        if "SELECT review_id, visit_id, reviewed_by, decision" in query:
            return [("FR-REVIEW", "FV-VISIT", "Supervisor", self.review_decision, self.review_notes)]
        if "SELECT review.visit_id" in query:
            return [("FV-VISIT",)]
        if "INSERT INTO public.inspection_visits" in query:
            return [("FV-VISIT",)]
        if "UPDATE public.inspection_visits" in query:
            return [("FV-VISIT")]
        if "SELECT visit_id, case_id" in query:
            return [
                (
                    "FV-VISIT",
                    "FG-CASE",
                    "Scheduled",
                    date(2026, 12, 15),
                    "Submitted" if self.submitted else "Draft",
                    "Observed",
                    datetime(2026, 12, 15, tzinfo=timezone.utc) if self.submitted else None,
                )
            ]
        if "SELECT item_id, finding" in query:
            return [
                (
                    "FC-ITEM",
                    "Clean floor",
                    "Sanitize",
                    "Completed",
                    "Done",
                    False,
                    True,
                    "Inspector A",
                    datetime(2026, 12, 1, tzinfo=timezone.utc),
                )
            ]
        if "INSERT INTO public.event_outbox" in query and self.fail_outbox:
            raise RuntimeError("outbox insert failed")
        return []

    def close(self):
        pass


def event():
    return {
        "event_id": "stable-event-id",
        "event_type": "case_created",
        "occurred_at": "2026-12-15T12:00:00+00:00",
        "aggregate_id": "FG-CASE",
        "data": {"case_id": "FG-CASE", "inspection_id": 42, "status": "OPEN"},
    }


class EventFlowTests(unittest.TestCase):
    def test_topic_names_do_not_collide_after_dot_normalization(self):
        topics = (
            set(TOPICS.values())
            | set(STATE_TOPICS.values())
            | {REJECTED_TOPIC}
        )
        normalized = [topic.replace(".", "_") for topic in topics]
        self.assertEqual(len(normalized), len(set(normalized)))

    def test_initialization_migrates_pending_state_topic_names(self):
        connection = FakeLakebase()
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.initialize_lakebase()

        migrations = {
            parameters["previous_topic"]: parameters["topic"]
            for query, parameters in connection.calls
            if "UPDATE public.event_outbox" in query
        }
        self.assertEqual(
            migrations,
            {
                f"foodguard.case.{state.lower()}": topic
                for state, topic in STATE_TOPICS.items()
            },
        )

    def test_topic_initialization_succeeds_when_topics_already_exist(self):
        admin = types.SimpleNamespace(
            list_topics=lambda timeout: types.SimpleNamespace(
                topics={
                    name: object()
                    for name in (
                        set(TOPICS.values())
                        | set(STATE_TOPICS.values())
                        | {REJECTED_TOPIC}
                    )
                }
            ),
            create_topics=lambda _topics: self.fail(
                "create_topics must not be called when all topics exist"
            ),
        )
        with patch("kafka.create_topics.AdminClient", return_value=admin):
            create_topics()

    def test_outbox_retry_reuses_event_id_until_acknowledged(self):
        pending = [
            (
                "stable-event-id",
                "foodguard.case_created",
                "FG-CASE",
                event(),
            )
        ]
        attempts = []

        def fetch_pending():
            return pending

        def record(deliveries):
            attempts.append(deliveries)
            if deliveries[0][1] is None:
                pending.clear()

        failed = FakeProducer("broker temporarily unavailable")

        self.assertEqual(
            publish_pending(failed, fetch_pending, record),
            0,
        )
        self.assertEqual(attempts, [[("stable-event-id", "broker temporarily unavailable")]])

        delivered = FakeProducer()
        self.assertEqual(
            publish_pending(delivered, fetch_pending, record),
            1,
        )
        self.assertEqual(attempts[-1], [("stable-event-id", None)])
        self.assertEqual(json.loads(delivered.messages[0][2])["event_id"], "stable-event-id")
        self.assertEqual(pending, [])

    def test_outbox_reads_events_in_insertion_order(self):
        connection = FakeLakebase()
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            self.assertEqual(repositories.read_pending_outbox(), [])

        query = connection.calls[0][0]
        self.assertIn("ORDER BY outbox_sequence", query)

    def test_failed_offset_commit_replays_idempotently(self):
        seen = set()

        def record(consumer_name, value):
            key = (consumer_name, value["event_id"])
            if key in seen:
                return False
            seen.add(key)
            return True

        consumer = FakeConsumer(fail_commit=True)
        message = FakeMessage(event())
        with self.assertRaisesRegex(RuntimeError, "failed to commit"):
            process_message(
                consumer,
                message,
                workflow_handler=lambda value: record("workflow", value),
            )

        consumer.fail_commit = False
        self.assertFalse(
            process_message(
                consumer,
                message,
                workflow_handler=lambda value: record("workflow", value),
            )
        )
        self.assertEqual(consumer.commits, 2)

    def test_consumer_does_not_commit_when_processing_fails(self):
        def fail_to_record(*_args):
            raise RuntimeError("database unavailable")

        consumer = FakeConsumer()
        with self.assertRaises(RuntimeError):
            process_message(
                consumer,
                FakeMessage(event()),
                workflow_handler=lambda value: fail_to_record("workflow", value),
            )
        self.assertEqual(consumer.commits, 0)

    def test_workflow_dispatches_only_validated_business_inputs(self):
        handled = []
        self.assertTrue(
            process_event(
                event(),
                workflow_handler=lambda value: handled.append(value) or True,
            )
        )
        self.assertEqual(handled, [event()])

    def test_workflow_routes_creation_assignment_and_work_start(self):
        test_cases = [
            (event(), "OPEN", STATE_TOPICS["OPEN"]),
            (
                {
                    **event(),
                    "event_type": "case_assigned",
                    "data": {
                        "case_id": "FG-CASE",
                        "inspector": "Inspector A",
                        "due_date": "2026-12-15",
                    },
                },
                "OPEN",
                STATE_TOPICS["ASSIGNED"],
            ),
            (
                {
                    **event(),
                    "event_type": "case_work_started",
                    "data": {
                        "case_id": "FG-CASE",
                        "visit_id": "FV-VISIT",
                        "inspector": "Inspector A",
                    },
                },
                "ASSIGNED",
                STATE_TOPICS["IN_PROGRESS"],
            ),
        ]
        for event_value, case_status, expected_topic in test_cases:
            with self.subTest(event_type=event_value["event_type"]):
                connection = FakeLakebase(case_status=case_status)
                with patch("repositories.connection.connect_lakebase",
                    return_value=connection,
                ):
                    repositories.process_workflow_event(event_value)
                routed = next(
                    parameters
                    for query, parameters in connection.calls
                    if "INSERT INTO public.event_outbox" in query
                )
                self.assertEqual(routed["topic"], expected_topic)

    def test_workflow_rejects_output_events_as_inputs(self):
        output_event = {
            **event(),
            "event_type": "case_state_changed",
        }
        with self.assertRaisesRegex(ValueError, "Unsupported event type"):
            process_event(output_event)

    def test_case_and_outbox_commit_together(self):
        connection = FakeLakebase()
        checklist = [
            {
                "finding": "Check the reported issue.",
                "corrective_action": "If confirmed, correct the issue.",
                "suggested_by_ai": False,
                "inspector_verified": False,
            }
        ]
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            case = repositories.create_inspection_case(
                42, "Inspector A", date(2026, 12, 15), checklist
            )
        queries = [query for query, _ in connection.calls]
        self.assertEqual(case["case_id"], "FG-CASE")
        checklist_index = next(
            i
            for i, query in enumerate(queries)
            if "INSERT INTO public.case_checklist_items" in query
        )
        outbox_index = next(
            i
            for i, query in enumerate(queries)
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertLess(queries.index("BEGIN"), checklist_index)
        self.assertLess(checklist_index, outbox_index)
        self.assertLess(queries.index("BEGIN"), outbox_index)
        self.assertEqual(queries[-1], "COMMIT")
        outbox = next(
            params
            for query, params in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertEqual(json.loads(outbox["payload"])["event_type"], "case_created")

    def test_outbox_failure_rolls_back_case(self):
        connection = FakeLakebase(fail_outbox=True)
        checklist = [
            {
                "finding": "Check the reported issue.",
                "corrective_action": "If confirmed, correct the issue.",
                "suggested_by_ai": False,
                "inspector_verified": False,
            }
        ]
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            with self.assertRaisesRegex(RuntimeError, "outbox insert failed"):
                repositories.create_inspection_case(
                    42, None, date(2026, 12, 15), checklist
                )
        self.assertEqual(connection.calls[-1][0], "ROLLBACK")

    def test_scheduled_visit_copies_the_case_checklist(self):
        connection = FakeLakebase()
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            visit = repositories.create_inspection_visit(
                "FG-CASE",
                "Scheduled",
                date(2026, 12, 15),
            )

        self.assertEqual(visit["visit_id"], "FV-VISIT")
        copy = next(
            query
            for query, _ in connection.calls
            if "INSERT INTO public.visit_checklist_items" in query
        )
        self.assertIn("FROM public.case_checklist_items", copy)
        self.assertIn("inspector_verified", copy)
        self.assertEqual(connection.calls[-1][0], "COMMIT")

    def test_assignment_event_contains_updated_assignee(self):
        connection = FakeLakebase()
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.update_case_assignment(
                "FG-CASE", "Inspector B", date(2026, 12, 16)
            )
        outbox = next(
            params
            for query, params in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        payload = json.loads(outbox["payload"])
        self.assertEqual(payload["event_type"], "case_assigned")
        self.assertEqual(payload["data"]["inspector"], "Inspector B")
        self.assertEqual(connection.calls[-1][0], "COMMIT")

    def test_submission_emits_one_consolidated_visit_event(self):
        connection = FakeLakebase(submitted=True)
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.save_inspection_visit(
                "FV-VISIT",
                "Observed",
                [
                    {
                        "finding": "Clean floor",
                        "corrective_action": "Sanitize",
                        "status": "Completed",
                        "observations": "Done",
                        "suggested_by_ai": False,
                        "inspector_verified": True,
                    }
                ],
                submit=True,
            )
        events = [
            params
            for query, params in connection.calls
            if "INSERT INTO public.event_outbox" in query
        ]
        self.assertEqual(len(events), 1)
        payload = json.loads(events[0]["payload"])
        self.assertEqual(payload["event_type"], "inspection_visit_submitted")
        self.assertEqual(
            payload["data"]["checklist"][0]["finding"],
            "Clean floor",
        )
        self.assertEqual(
            payload["data"]["checklist"][0]["verified_by"],
            "Inspector A",
        )
        self.assertEqual(
            payload["data"]["checklist"][0]["verified_at"],
            "2026-12-01T00:00:00+00:00",
        )
        self.assertNotIn("case_status", payload["data"])
        self.assertFalse(any("UPDATE public.inspection_cases" in query for query, _ in connection.calls))
        self.assertEqual(connection.calls[-1][0], "COMMIT")

    def test_visit_submission_does_not_change_case_state_before_workflow_validation(self):
        connection = FakeLakebase(submitted=True)
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.save_inspection_visit(
                "FV-VISIT",
                "Still needs work",
                [
                    {
                        "finding": "Check cold holding",
                        "corrective_action": "Restore safe cold holding",
                        "status": "Partially Completed",
                        "observations": "Unit remains warm",
                        "suggested_by_ai": False,
                        "inspector_verified": False,
                    }
                ],
                submit=True,
            )

        self.assertFalse(
            any("UPDATE public.inspection_cases" in query for query, _ in connection.calls)
        )
        visit_event = next(
            parameters
            for query, parameters in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertNotIn("case_status", json.loads(visit_event["payload"])["data"])

    def test_supervisor_review_is_audited_and_emits_an_input_event(self):
        connection = FakeLakebase(case_status="UNDER_REVIEW")
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            case = repositories.record_supervisor_review(
                "FG-CASE",
                "Supervisor",
                "Reviewed.",
                "approve",
            )

        self.assertEqual(case["status"], "UNDER_REVIEW")
        self.assertTrue(
            any("INSERT INTO public.supervisor_reviews" in query for query, _ in connection.calls)
        )
        review_event = next(
            parameters
            for query, parameters in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        payload = json.loads(review_event["payload"])
        self.assertEqual(payload["event_type"], "supervisor_reviewed")
        self.assertEqual(payload["data"]["reviewed_by"], "Supervisor")
        self.assertEqual(payload["data"]["decision"], "approve")
        self.assertFalse(
            any("UPDATE public.inspection_cases" in query for query, _ in connection.calls)
        )
        self.assertEqual(connection.calls[-1][0], "COMMIT")

    def test_workflow_routes_completed_verified_visit_to_under_review(self):
        complete_connection = FakeLakebase(
            case_status="IN_PROGRESS",
            completion_items=[
                ("Completed", "Inspector A", datetime(2026, 12, 1, tzinfo=timezone.utc)),
                ("Completed", "Inspector A", datetime(2026, 12, 1, tzinfo=timezone.utc)),
            ],
        )
        submitted_event = {
            **event(),
            "event_type": "inspection_visit_submitted",
            "data": {"case_id": "FG-CASE", "visit_id": "FV-VISIT"},
        }
        with patch("repositories.connection.connect_lakebase", return_value=complete_connection):
            self.assertTrue(repositories.process_workflow_event(submitted_event))
        update = next(
            parameters
            for query, parameters in complete_connection.calls
            if "UPDATE public.inspection_cases" in query
        )
        routed = next(
            parameters
            for query, parameters in complete_connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertEqual(update["status"], "UNDER_REVIEW")
        self.assertEqual(routed["topic"], STATE_TOPICS["UNDER_REVIEW"])

        incomplete_connection = FakeLakebase(
            case_status="IN_PROGRESS",
            completion_items=[
                ("Completed", "Inspector A", datetime(2026, 12, 1, tzinfo=timezone.utc)),
                ("Completed", None, None),
            ],
        )
        with patch("repositories.connection.connect_lakebase", return_value=incomplete_connection):
            repositories.process_workflow_event(submitted_event)
        followup = next(
            parameters
            for query, parameters in incomplete_connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertEqual(followup["topic"], STATE_TOPICS["AWAITING_FOLLOWUP"])

    def test_workflow_closes_only_after_validated_supervisor_approval(self):
        connection = FakeLakebase(
            case_status="UNDER_REVIEW",
            review_decision="approve",
            review_notes="Reviewed.",
        )
        review_event = {
            **event(),
            "event_type": "supervisor_reviewed",
            "data": {
                "case_id": "FG-CASE",
                "review_id": "FR-REVIEW",
                "visit_id": "FV-VISIT",
                "decision": "approve",
                "reviewed_by": "Supervisor",
                "review_notes": "Reviewed.",
            },
        }
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.process_workflow_event(review_event)
        update = next(
            parameters
            for query, parameters in connection.calls
            if "UPDATE public.inspection_cases" in query and "SET status" in query
        )
        state_event = next(
            parameters
            for query, parameters in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertEqual(update["status"], "CLOSED")
        self.assertEqual(state_event["topic"], STATE_TOPICS["CLOSED"])

    def test_supervisor_followup_decision_routes_back_to_followup(self):
        connection = FakeLakebase(
            case_status="UNDER_REVIEW",
            review_decision="request_followup",
            review_notes="More work is required.",
        )
        review_event = {
            **event(),
            "event_type": "supervisor_reviewed",
            "data": {
                "case_id": "FG-CASE",
                "review_id": "FR-REVIEW",
                "visit_id": "FV-VISIT",
                "decision": "request_followup",
                "reviewed_by": "Supervisor",
                "review_notes": "More work is required.",
            },
        }
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.process_workflow_event(review_event)
        update = next(
            parameters
            for query, parameters in connection.calls
            if "UPDATE public.inspection_cases" in query and "SET status" in query
        )
        state_event = next(
            parameters
            for query, parameters in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertEqual(update["status"], "AWAITING_FOLLOWUP")
        self.assertEqual(state_event["topic"], STATE_TOPICS["AWAITING_FOLLOWUP"])

    def test_workflow_routes_stale_transition_to_rejected_topic(self):
        connection = FakeLakebase(case_status="IN_PROGRESS")
        assignment_event = {
            **event(),
            "event_type": "case_assigned",
            "data": {
                "case_id": "FG-CASE",
                "inspector": "Inspector A",
                "due_date": "2026-12-15",
            },
        }
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.process_workflow_event(assignment_event)
        rejected = next(
            parameters
            for query, parameters in connection.calls
            if "INSERT INTO public.event_outbox" in query
        )
        self.assertEqual(rejected["topic"], REJECTED_TOPIC)

    def test_draft_save_does_not_publish_submission_event(self):
        connection = FakeLakebase()
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            repositories.save_inspection_visit(
                "FV-VISIT",
                "Draft observation",
                [
                    {
                        "finding": "Clean floor",
                        "corrective_action": "Sanitize",
                        "status": "Not Verified",
                        "observations": "",
                        "suggested_by_ai": True,
                        "inspector_verified": False,
                    }
                ],
            )
        self.assertFalse(
            any(
                "INSERT INTO public.event_outbox" in query
                for query, _ in connection.calls
            )
        )

    def test_workflow_consumer_receipt_deduplicates_before_processing(self):
        connection = FakeLakebase(new_consumer_event=False)
        with patch("repositories.connection.connect_lakebase", return_value=connection):
            self.assertFalse(repositories.process_workflow_event(event()))
        query, parameters = connection.calls[1]
        self.assertIn("ON CONFLICT (consumer_name, event_id) DO NOTHING", query)
        self.assertEqual(parameters["event_id"], "stable-event-id")
        self.assertEqual(connection.calls[-1][0], "ROLLBACK")


if __name__ == "__main__":
    unittest.main()
