"""Async AI summary jobs: 202 start, polling, fallback, caching."""

import time
import unittest
from unittest.mock import patch

import ai_jobs
from fastapi.testclient import TestClient

from app import app

from conftest import API_HEADERS

VIOLATIONS = [
    {
        "code": 33,
        "description": "Cold holding",
        "comments": "Food held above safe temperature (priority).",
        "tier": "critical",
        "repeat": True,
    },
    {
        "code": 44,
        "description": "Hand washing",
        "comments": "Sink inaccessible.",
        "tier": "minor",
        "repeat": False,
    },
]


class SummaryJobTests(unittest.TestCase):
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
        self._clear_jobs()
        self.addCleanup(self._clear_jobs)

    @staticmethod
    def _clear_jobs() -> None:
        with ai_jobs._lock:
            ai_jobs._jobs.clear()

    def _wait_done(self, inspection_id: int, timeout: float = 10.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = self.client.get(
                f"/api/inspections/{inspection_id}/summary-jobs",
                headers=API_HEADERS,
            )
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["status"] in {"done", "error"}:
                return job
            time.sleep(0.05)
        raise AssertionError("Summary job did not finish in time.")

    def test_unknown_inspection_returns_404(self) -> None:
        with patch(
            "routers.ai_jobs.read_inspection_violations", return_value=None
        ):
            response = self.client.post(
                "/api/inspections/999999/summary-jobs",
                headers=API_HEADERS,
            )
        self.assertEqual(response.status_code, 404)

    def test_job_completes_with_ai_result(self) -> None:
        def fake_violations(_inspection_id):
            return VIOLATIONS

        with (
            patch(
                "routers.ai_jobs.read_inspection_violations",
                side_effect=fake_violations,
            ),
            patch("ai_jobs.read_inspection_violations", side_effect=fake_violations),
            patch(
                "ai_jobs.summarize_violations",
                return_value="Two violations, cold holding repeated.",
            ),
            patch("ai_jobs.establishment_key_for_inspection", return_value=123),
            patch(
                "ai_jobs.read_establishment_checklist_context",
                return_value={
                    "establishment_key": 123,
                    "inspection_id": 7001,
                    "violations": VIOLATIONS,
                    "history_context": [],
                    "has_case_checklist_context": False,
                },
            ),
            patch("ai_jobs.checklist_suggestions", return_value=[]),
            patch("ai_jobs.ai_resource_session"),
        ):
            response = self.client.post(
                "/api/inspections/7001/summary-jobs",
                headers=API_HEADERS,
            )
            self.assertEqual(response.status_code, 202, response.text)
            job = self._wait_done(7001)

        self.assertEqual(job["status"], "done")
        self.assertEqual(job["result"]["source"], "ai")
        self.assertIn("cold holding", job["result"]["summary"].lower())

    def test_model_failure_returns_rule_based_fallback(self) -> None:
        def fake_violations(_inspection_id):
            return VIOLATIONS

        with (
            patch(
                "routers.ai_jobs.read_inspection_violations",
                side_effect=fake_violations,
            ),
            patch("ai_jobs.read_inspection_violations", side_effect=fake_violations),
            patch(
                "ai_jobs.summarize_violations",
                side_effect=RuntimeError("ollama down"),
            ),
            patch("ai_jobs.establishment_key_for_inspection", return_value=123),
            patch("ai_jobs.read_similar_establishment_context", return_value=[]),
        ):
            response = self.client.post(
                "/api/inspections/7002/summary-jobs",
                headers=API_HEADERS,
            )
            self.assertEqual(response.status_code, 202, response.text)
            job = self._wait_done(7002)

        self.assertEqual(job["status"], "done")
        self.assertEqual(job["result"]["source"], "fallback")
        self.assertEqual(len(job["result"]["suggested_checklist"]), 2)
        self.assertTrue(job["result"]["suggested_checklist"][0]["suggested_by_ai"])

    def test_completed_job_is_cached_and_not_rerun(self) -> None:
        def fake_violations(_inspection_id):
            return VIOLATIONS

        summarize = patch(
            "ai_jobs.summarize_violations", return_value="Cached summary."
        )
        with (
            patch(
                "routers.ai_jobs.read_inspection_violations",
                side_effect=fake_violations,
            ),
            patch("ai_jobs.read_inspection_violations", side_effect=fake_violations),
            summarize as summarize_mock,
            patch("ai_jobs.establishment_key_for_inspection", return_value=123),
            patch(
                "ai_jobs.read_establishment_checklist_context",
                return_value={
                    "establishment_key": 123,
                    "inspection_id": 7003,
                    "violations": VIOLATIONS,
                    "history_context": [],
                    "has_case_checklist_context": False,
                },
            ),
            patch("ai_jobs.checklist_suggestions", return_value=[]),
            patch("ai_jobs.ai_resource_session"),
        ):
            first = self.client.post(
                "/api/inspections/7003/summary-jobs", headers=API_HEADERS
            )
            self.assertEqual(first.status_code, 202, first.text)
            self._wait_done(7003)

            second = self.client.post(
                "/api/inspections/7003/summary-jobs", headers=API_HEADERS
            )

        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json()["status"], "done")
        self.assertEqual(second.json()["result"]["summary"], "Cached summary.")
        self.assertEqual(summarize_mock.call_count, 1)

    def test_no_violations_returns_immediate_empty_result(self) -> None:
        with (
            patch(
                "routers.ai_jobs.read_inspection_violations",
                return_value=[],
            ),
            patch("ai_jobs.read_inspection_violations", return_value=[]),
        ):
            response = self.client.post(
                "/api/inspections/7004/summary-jobs", headers=API_HEADERS
            )
            job = self._wait_done(7004)

        self.assertEqual(job["status"], "done")
        self.assertEqual(job["result"]["summary"], ai_jobs.NO_VIOLATIONS_SUMMARY)
        self.assertEqual(job["result"]["suggested_checklist"], [])


if __name__ == "__main__":
    unittest.main()
