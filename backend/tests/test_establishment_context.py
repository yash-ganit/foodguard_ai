import unittest
from contextlib import nullcontext
from datetime import date, datetime, timezone
from typing import ContextManager
from unittest.mock import patch

import repositories


class FakeGoldCursor:
    def __init__(self, rows: list[tuple]) -> None:
        self.rows = rows

    def execute(self, query: str, parameters: list[int]) -> None:
        self.query = query
        self.parameters = parameters

    def fetchall(self) -> list[tuple]:
        return self.rows


class FakeGoldConnection:
    def __init__(self, rows: list[tuple]) -> None:
        self.rows = rows

    def cursor(self) -> ContextManager[FakeGoldCursor]:
        return nullcontext(FakeGoldCursor(self.rows))

    def close(self) -> None:
        return None


class FakeLakebaseConnection:
    def run(self, query: str, **_parameters) -> list[tuple]:
        if "FROM public.inspection_cases" in query:
            return [
                ("FG-12345678", 102, "CLOSED", "Inspector A", date(2026, 1, 15))
            ]
        if "FROM public.case_checklist_items" in query:
            return [
                (
                    "FG-12345678",
                    0,
                    "Check cold holding.",
                    "If confirmed, restore safe cold holding.",
                    True,
                    True,
                )
            ]
        if "FROM public.inspection_visits AS visit" in query:
            return [
                (
                    "FV-12345678",
                    "FG-12345678",
                    "Scheduled",
                    date(2026, 1, 10),
                    "Submitted",
                    "The unit remained warm.",
                    datetime(2026, 1, 10, 12, tzinfo=timezone.utc),
                    0,
                    "Check cold holding.",
                    "If confirmed, restore safe cold holding.",
                    "Partially Completed",
                    "Temperature remained too high.",
                    "Inspector A",
                    datetime(2026, 1, 10, 12, tzinfo=timezone.utc),
                )
            ]
        raise AssertionError(f"Unexpected Lakebase query: {query}")

    def close(self) -> None:
        return None


class EstablishmentContextTests(unittest.TestCase):
    def test_context_contains_all_gold_and_lakebase_history(self) -> None:
        gold_rows = [
            (
                102,
                20260101,
                "Routine",
                1,
                "High",
                "Fail",
                1,
                1,
                33,
                "Cold holding",
                "Food held above safe temperature.",
                "critical",
                True,
            ),
            (
                101,
                20250101,
                "Routine",
                2,
                "Medium",
                "Fail",
                1,
                0,
                44,
                "Hand washing",
                "Hand-washing sink was inaccessible.",
                "minor",
                False,
            ),
            (
                100,
                20240101,
                "Routine",
                3,
                "Low",
                "Pass",
                0,
                0,
                None,
                None,
                None,
                "minor",
                None,
            ),
        ]
        with (
            patch(
                "repositories.connection.connect_gold",
                return_value=FakeGoldConnection(gold_rows),
            ),
            patch(
                "repositories.connection.connect_lakebase",
                return_value=FakeLakebaseConnection(),
            ),
        ):
            context = repositories.read_establishment_checklist_context(123)

        self.assertIsNotNone(context)
        assert context is not None
        self.assertEqual(context["establishment_key"], 123)
        self.assertEqual(
            [item["inspection_id"] for item in context["violations"]],
            [102, 101],
        )
        self.assertEqual(
            [
                item["date"]
                for item in context["history_context"]
                if item["record_type"] == "gold_inspection"
            ],
            ["2026-01-01", "2025-01-01", "2024-01-01"],
        )
        self.assertTrue(context["has_case_checklist_context"])
        self.assertIn(
            "case_checklist",
            [item["record_type"] for item in context["history_context"]],
        )
        visit_item = next(
            item
            for item in context["history_context"]
            if item["record_type"] == "visit_checklist_item"
        )
        self.assertEqual(visit_item["result"], "Partially Completed")
        self.assertEqual(
            visit_item["observations"],
            "Temperature remained too high.",
        )


if __name__ == "__main__":
    unittest.main()
