import unittest
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app

from conftest import API_HEADERS


class CaseWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        initialize = patch("app.initialize_lakebase")
        verify = patch("app.verify_gold_tables")
        initialize.start()
        verify.start()
        self.addCleanup(verify.stop)
        self.addCleanup(initialize.stop)
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_dashboard_accepts_unassigned_cases(self) -> None:
        with patch(
            "routers.dashboard.load_dashboard",
            return_value={
                "cases": [
                    {
                        "id": "FG-12345678",
                        "establishment": "Example market",
                        "address": "123 Main Street",
                        "risk": "High",
                        "status": "OPEN",
                        "inspector": None,
                        "due": "Dec 15",
                        "due_date": "2026-12-15",
                    }
                ],
                "summary": {
                    "open_cases": 1,
                    "awaiting_visit": 1,
                    "high_risk": 1,
                    "under_review": 0,
                    "awaiting_followup": 0,
                },
            },
        ):
            response = self.client.get("/api/dashboard", headers=API_HEADERS)

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNone(response.json()["cases"][0]["inspector"])

    def test_create_case_accepts_optional_inspector_and_persists_checklist(self) -> None:
        checklist = [
            {
                "finding": "Check the reported cold storage issue.",
                "corrective_action": "If confirmed, restore safe cold holding.",
                "suggested_by_ai": False,
                "inspector_verified": False,
            }
        ]
        created_case = {
            "case_id": "FG-12345678",
            "inspection_id": 42,
            "status": "OPEN",
            "inspector": None,
            "due_date": date(2026, 12, 15),
        }
        with (
            patch("routers.cases.inspection_exists", return_value=True),
            patch(
                "routers.cases.create_inspection_case",
                return_value=created_case,
            ) as create_case,
        ):
            response = self.client.post(
                "/api/cases",
                json={
                    "inspection_id": 42,
                    "due_date": "2026-12-15",
                    "checklist": checklist,
                },
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertIsNone(create_case.call_args.args[1])
        self.assertEqual(
            create_case.call_args.args[3][0]["finding"],
            checklist[0]["finding"],
        )
        self.assertEqual(response.json()["checklist"], checklist)
        self.assertIsNone(response.json()["inspector"])

    def test_case_creation_rejects_unapproved_ai_suggestions(self) -> None:
        with (
            patch("routers.cases.inspection_exists", return_value=True),
            patch("routers.cases.create_inspection_case") as create_case,
        ):
            response = self.client.post(
                "/api/cases",
                json={
                    "inspection_id": 42,
                    "due_date": "2026-12-15",
                    "checklist": [
                        {
                            "finding": "Check the reported issue.",
                            "corrective_action": "If confirmed, correct the issue.",
                            "suggested_by_ai": True,
                            "inspector_verified": False,
                        }
                    ],
                },
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("approve", response.json()["detail"])
        create_case.assert_not_called()

    def test_case_checklist_changes_persist_only_after_approval(self) -> None:
        checklist = [
            {
                "finding": "Check the reported issue.",
                "corrective_action": "If confirmed, correct the issue.",
                "suggested_by_ai": True,
                "inspector_verified": True,
            }
        ]
        with patch(
            "routers.cases.persist_case_checklist",
            return_value=checklist,
        ) as persist:
            response = self.client.put(
                "/api/cases/FG-12345678/checklist",
                json={"checklist": checklist},
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), checklist)
        self.assertEqual(persist.call_args.args[1], checklist)

        unapproved = [dict(checklist[0], inspector_verified=False)]
        with patch("routers.cases.persist_case_checklist") as persist:
            response = self.client.put(
                "/api/cases/FG-12345678/checklist",
                json={"checklist": unapproved},
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("approve", response.json()["detail"])
        persist.assert_not_called()

    def test_visit_scheduling_requires_approved_case_checklist(self) -> None:
        checklist = [
            {
                "finding": "Check the reported issue.",
                "corrective_action": "If confirmed, correct the issue.",
                "suggested_by_ai": True,
                "inspector_verified": False,
            }
        ]
        with (
            patch("routers.cases.load_case_checklist", return_value=checklist),
            patch("routers.cases.create_inspection_visit") as create_visit,
        ):
            response = self.client.post(
                "/api/cases/FG-12345678/visits",
                json={"visit_type": "Scheduled", "visit_date": "2026-12-15"},
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("approve", response.json()["detail"])
        create_visit.assert_not_called()

    def test_visit_work_cannot_start_without_an_assigned_inspector(self) -> None:
        with patch("routers.visits.start_inspection_visit", return_value=None):
            response = self.client.post(
                "/api/visits/visit-test/start", headers=API_HEADERS
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("Assign an inspector", response.json()["detail"])

    def test_supervisor_review_requires_a_supported_decision(self) -> None:
        with patch("routers.cases.record_supervisor_review") as review_case:
            response = self.client.post(
                "/api/cases/FG-12345678/supervisor-review",
                json={
                    "reviewed_by": "Supervisor",
                    "review_notes": "All visit items reviewed.",
                    "decision": "close_anyway",
                },
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 422)
        review_case.assert_not_called()

    def test_supervisor_approval_records_reviewer_and_notes(self) -> None:
        review_case = {
            "case_id": "FG-12345678",
            "inspection_id": 42,
            "status": "UNDER_REVIEW",
            "inspector": None,
            "due_date": date(2026, 12, 15),
        }
        with patch(
            "routers.cases.record_supervisor_review",
            return_value=review_case,
        ) as save_review:
            response = self.client.post(
                "/api/cases/FG-12345678/supervisor-review",
                json={
                    "reviewed_by": "  Supervisor  ",
                    "review_notes": "  All visit items reviewed.  ",
                    "decision": "approve",
                },
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "UNDER_REVIEW")
        self.assertEqual(response.json()["decision"], "approve")
        self.assertEqual(
            save_review.call_args.args,
            (
                "FG-12345678",
                "Supervisor",
                "All visit items reviewed.",
                "approve",
            ),
        )

    def test_supervisor_review_requires_under_review_case(self) -> None:
        with patch(
            "routers.cases.read_case_supervisor_review", return_value=None
        ):
            response = self.client.get(
                "/api/cases/FG-12345678/supervisor-review",
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 409)

    def test_case_review_is_rejected_when_repository_rejects_readiness(self) -> None:
        with patch("routers.cases.record_supervisor_review", return_value=None):
            response = self.client.post(
                "/api/cases/FG-12345678/supervisor-review",
                json={
                    "reviewed_by": "Supervisor",
                    "review_notes": "Review completed.",
                    "decision": "approve",
                },
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()
