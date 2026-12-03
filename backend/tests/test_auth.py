"""API key authentication: header required on /api/*, login, exemptions."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import API_KEY, app


class AuthTests(unittest.TestCase):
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
        self.headers = {"X-API-Key": API_KEY}

    def test_health_is_exempt(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)

    def test_missing_key_is_rejected(self) -> None:
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 401)
        self.assertIn("X-API-Key", response.json()["detail"])

    def test_wrong_key_is_rejected(self) -> None:
        response = self.client.get(
            "/api/dashboard", headers={"X-API-Key": "wrong-key"}
        )
        self.assertEqual(response.status_code, 401)

    def test_correct_key_is_accepted(self) -> None:
        with patch(
            "routers.dashboard.load_dashboard",
            return_value={
                "cases": [],
                "summary": {
                    "open_cases": 0,
                    "awaiting_visit": 0,
                    "high_risk": 0,
                    "under_review": 0,
                    "awaiting_followup": 0,
                },
            },
        ):
            response = self.client.get("/api/dashboard", headers=self.headers)
        self.assertEqual(response.status_code, 200)

    def test_login_rejects_wrong_key(self) -> None:
        response = self.client.post(
            "/api/auth/login", json={"api_key": "wrong-key"}
        )
        self.assertEqual(response.status_code, 401)

    def test_login_accepts_correct_key(self) -> None:
        response = self.client.post(
            "/api/auth/login", json={"api_key": API_KEY}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_login_does_not_require_header(self) -> None:
        response = self.client.post(
            "/api/auth/login", json={"api_key": API_KEY}
        )
        self.assertEqual(response.status_code, 200)

    def test_whoami_reports_configured_key(self) -> None:
        response = self.client.get("/api/auth/whoami", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["key_configured"])


if __name__ == "__main__":
    unittest.main()
