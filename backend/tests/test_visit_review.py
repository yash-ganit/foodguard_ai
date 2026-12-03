import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from summarizer import recommend_corrective_actions

from conftest import API_HEADERS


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

    def test_checklist_generation_uses_case_history_without_citations(self) -> None:
        history_context = [
            {
                "record_type": "visit_checklist_item",
                "finding": "Check cold holding.",
                "corrective_action": "Restore safe cold holding.",
                "result": "Partially Completed",
                "observations": "Unit remained warm.",
            }
        ]
        recommendation = {
            "finding": "Check whether cold storage is at a safe temperature.",
            "corrective_action": "If confirmed, restore safe cold holding.",
        }
        model_response = (
            '{"items": [{"finding": "Check whether cold storage is at a safe '
            'temperature.", "corrective_action": "If confirmed, restore safe '
            'cold holding."}]}'
        )
        with (
            patch(
                "summarizer.retrieve_knowledge",
                return_value=[
                    {
                        "source": "food safety guide",
                        "page_number": 1,
                        "content": "Maintain safe cold holding.",
                    }
                ],
            ) as retrieve,
            patch(
                "summarizer._generate",
                return_value=model_response,
            ) as generate,
        ):
            result = recommend_corrective_actions(123, [], history_context)

        self.assertIn("case-management records", retrieve.call_args.args[0])
        self.assertIn("visit_checklist_item", generate.call_args.args[0])
        self.assertEqual(result, [recommendation])

    def test_followup_suggestions_use_establishment_history_context(self) -> None:
        recommendations = [
            {
                "finding": "Check whether cold storage is at a safe temperature.",
                "corrective_action": "If confirmed, restore safe cold holding.",
            }
        ]
        context = {
            "establishment_key": 123,
            "inspection_id": 42,
            "violations": [{"inspection_id": 42, "code": 33}],
            "history_context": [
                {"record_type": "gold_inspection", "inspection_id": 42},
                {
                    "record_type": "case_checklist",
                    "finding": "Check cold holding.",
                    "corrective_action": "Restore safe cold holding.",
                },
            ],
            "has_case_checklist_context": True,
        }
        with (
            patch(
                "routers.cases.read_open_case_establishment_key",
                return_value=123,
            ),
            patch(
                "routers.cases.read_establishment_checklist_context",
                return_value=context,
            ) as read_context,
            patch(
                "ai_jobs.recommend_corrective_actions",
                return_value=recommendations,
            ) as recommend,
            patch("ai_jobs.ai_resource_session"),
        ):
            response = self.client.get(
                "/api/cases/case-test/checklist-suggestions",
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 200)
        read_context.assert_called_once_with(123)
        self.assertEqual(
            recommend.call_args.args,
            (123, context["violations"]),
        )
        self.assertEqual(
            recommend.call_args.kwargs["history_context"],
            context["history_context"],
        )
        self.assertEqual(
            response.json(),
            {
                "checklist": [
                    {
                        **recommendations[0],
                        "suggested_by_ai": True,
                        "inspector_verified": False,
                    }
                ],
                "source": "ai",
            },
        )

    def test_establishment_suggestions_use_same_history_context(self) -> None:
        context = {
            "establishment_key": 123,
            "inspection_id": 42,
            "violations": [{"inspection_id": 42, "code": 33}],
            "history_context": [
                {"record_type": "gold_inspection", "inspection_id": 42}
            ],
            "has_case_checklist_context": False,
        }
        with (
            patch(
                "routers.establishments.read_establishment_checklist_context",
                return_value=context,
            ),
            patch(
                "ai_jobs.recommend_corrective_actions",
                return_value=[
                    {
                        "finding": "Check whether cold storage is safe.",
                        "corrective_action": "If confirmed, restore safe holding.",
                    }
                ],
            ) as recommend,
            patch("ai_jobs.ai_resource_session"),
        ):
            response = self.client.get(
                "/api/establishments/123/checklist-suggestions",
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(recommend.call_args.args, (123, context["violations"]))
        self.assertEqual(
            recommend.call_args.kwargs["history_context"],
            context["history_context"],
        )

    def test_empty_establishment_history_still_requests_generic_suggestions(
        self,
    ) -> None:
        """A clean establishment (no violations, no case history) must still
        get a useful checklist \u2014 generic food-safety guidance \u2014 rather than
        an empty result, per the three-tier suggestion design."""
        context = {
            "establishment_key": 123,
            "inspection_id": 42,
            "violations": [],
            "history_context": [{"record_type": "gold_inspection"}],
            "has_case_checklist_context": False,
            "similar_establishments": [],
        }
        generic_recommendation = {
            "finding": "Check whether hand-washing supplies are stocked.",
            "corrective_action": "If confirmed missing, restock supplies.",
        }
        with (
            patch(
                "routers.establishments.read_establishment_checklist_context",
                return_value=context,
            ),
            patch(
                "ai_jobs.recommend_corrective_actions",
                return_value=[generic_recommendation],
            ) as recommend,
            patch("ai_jobs.ai_resource_session") as ai_session,
        ):
            response = self.client.get(
                "/api/establishments/123/checklist-suggestions",
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "ai")
        self.assertEqual(
            response.json()["checklist"],
            [
                {
                    **generic_recommendation,
                    "suggested_by_ai": True,
                    "inspector_verified": False,
                }
            ],
        )
        recommend.assert_called_once()
        self.assertEqual(
            recommend.call_args.kwargs.get("similar_establishments"),
            [],
        )
        ai_session.assert_called_once()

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
        with patch("routers.visits.save_inspection_visit") as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "Visit complete", "checklist": checklist},
                headers=API_HEADERS,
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
            "routers.visits.save_inspection_visit",
            return_value=_saved_visit(checklist),
        ) as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "Visit complete", "checklist": checklist},
                headers=API_HEADERS,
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
        with patch("routers.visits.save_inspection_visit") as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "", "checklist": checklist},
                headers=API_HEADERS,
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
        with patch("routers.visits.save_inspection_visit") as save:
            response = self.client.post(
                "/api/visits/visit-test/submit",
                json={"observations": "", "checklist": checklist},
                headers=API_HEADERS,
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("observations", response.json()["detail"])
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
