import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


def _saved_visit(checklist: list[dict]) -> dict:
    verified_at = "2026-12-01T10:00:00+00:00"
    return {
        "visit_id": "visit-test",
        "case_id": "case-test",
        "visit_type": "Scheduled",
        "visit_date": date(2026, 12, 1),
        "status": "Submitted",
        "observations": "Visit complete",
        "submitted_at": "2026-12-01T10:00:00+00:00",
        "checklist": [
            {
                **item,
                "verified_by": "Inspector A",
                "verified_at": verified_at,
            }
            for item in checklist
        ],
    }


class VisitReviewTests(unittest.TestCase):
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

    def test_followup_suggestions_use_incomplete_visit_context(self) -> None:
        recommendations = [
            {
                "finding": "Check whether cold storage is at a safe temperature.",
                "corrective_action": "If confirmed, restore safe cold holding.",
            }
        ]
        with (
            patch(
                "app.read_case_followup_context",
                return_value={
                    "inspection_id": 42,
                    "outstanding_items": [
                        {
                            "finding": "Check cold holding.",
                            "corrective_action": "Restore safe cold holding.",
                            "status": "Partially Completed",
                            "observations": "Unit remained warm.",
                        }
                    ],
                },
            ),
            patch("app.read_inspection_violations", return_value=[{"code": 33}]),
            patch(
                "app.recommend_corrective_actions",
                return_value=recommendations,
            ) as recommend,
            patch("app.ai_resource_session"),
        ):
            response = self.client.get(
                "/api/cases/case-test/checklist-suggestions"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            recommend.call_args.args,
            (
                42,
                [{"code": 33}],
            ),
        )
        self.assertEqual(
            recommend.call_args.kwargs["followup_context"],
            [
                {
                    "finding": "Check cold holding.",
                    "corrective_action": "Restore safe cold holding.",
                    "status": "Partially Completed",
                    "observations": "Unit remained warm.",
                }
            ],
        )
        self.assertEqual(
            response.json(),
            [
                {
                    **recommendations[0],
                    "suggested_by_ai": True,
                    "inspector_verified": False,
                }
            ],
        )

    def test_submit_rejects_unapproved_ai_recommendations(self) -> None:
        checklist = [
            {
                "finding": "Check whether cold storage is at a safe temperature.",
                "corrective_action": "If confirmed, restore safe cold holding.",
                "status": "Completed",
                "observations": "Cold unit was holding at a safe temperature.",
                "suggested_by_ai": True,
                "inspector_verified": False,
            }
        ]
        with patch("app.save_inspection_visit") as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "Visit complete", "checklist": checklist},
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("approve", response.json()["detail"])
        save.assert_not_called()

    def test_approved_ai_recommendation_is_persisted_on_submission(self) -> None:
        checklist = [
            {
                "finding": "Check whether cold storage is at a safe temperature.",
                "corrective_action": "If confirmed, restore safe cold holding.",
                "status": "Completed",
                "observations": "Cold unit was holding at a safe temperature.",
                "suggested_by_ai": True,
                "inspector_verified": True,
            }
        ]
        with patch(
            "app.save_inspection_visit",
            return_value=_saved_visit(checklist),
        ) as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "Visit complete", "checklist": checklist},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "Submitted")
        self.assertTrue(response.json()["checklist"][0]["inspector_verified"])
        self.assertEqual(response.json()["checklist"][0]["verified_by"], "Inspector A")
        self.assertEqual(
            datetime.fromisoformat(
                response.json()["checklist"][0]["verified_at"].replace(
                    "Z",
                    "+00:00",
                )
            ),
            datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
        )
        self.assertEqual(
            save.call_args.args[2][0]["finding"],
            checklist[0]["finding"],
        )
        self.assertTrue(save.call_args.args[2][0]["inspector_verified"])
        self.assertTrue(save.call_args.args[3])

    def test_partially_completed_item_requires_inspector_observations(self) -> None:
        checklist = [
            {
                "finding": "Check the reported condition.",
                "corrective_action": "If confirmed, correct the condition.",
                "status": "Partially Completed",
                "observations": "",
                "suggested_by_ai": False,
                "inspector_verified": False,
            }
        ]
        with patch("app.save_inspection_visit") as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "", "checklist": checklist},
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("observations", response.json()["detail"])
        save.assert_not_called()

    def test_submit_requires_observations_for_completed_items(self) -> None:
        checklist = [
            {
                "finding": "Check the reported condition.",
                "corrective_action": "Correct the condition.",
                "status": "Completed",
                "observations": "",
                "suggested_by_ai": False,
                "inspector_verified": False,
            }
        ]
        with patch("app.save_inspection_visit") as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "", "checklist": checklist},
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("observations", response.json()["detail"])
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
