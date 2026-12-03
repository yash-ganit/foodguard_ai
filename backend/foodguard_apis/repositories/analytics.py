"""Aggregate analytics across cases, violations, and establishments.

Cases/overdue/time-to-close come from Lakebase (the operational database),
filterable by each case's due/close date. Violation and establishment
breakdowns come from Databricks Gold, the read-only historical inspection
data, filterable by inspection date. Each query is a single aggregated
round-trip, not a per-row application-level summarization.
"""

import logging
from typing import Any

from kafka.config import STATE_TOPICS

from . import connection
from .connection import (
    CASE_TABLE,
    ESTABLISHMENT_TABLE,
    INSPECTION_TABLE,
    INSPECTION_VIOLATION_TABLE,
    VIOLATION_TABLE,
)

logger = logging.getLogger(__name__)


def _date_key(value: str | None) -> int | None:
    """Convert an ISO date (YYYY-MM-DD) to Gold's integer date_key form."""
    return int(value.replace("-", "")) if value else None


def _date_filter_clause(start_date: str | None, end_date: str | None) -> tuple[str, list[int]]:
    """A reusable ``inspection.date_key BETWEEN ? AND ?``-style clause.

    Returns ``("TRUE", [])`` when neither bound is given, so callers can
    always splice the clause and parameters in unconditionally.
    """
    start_key = _date_key(start_date)
    end_key = _date_key(end_date)
    if start_key is None and end_key is None:
        return "TRUE", []
    if start_key is not None and end_key is not None:
        return "inspection.date_key BETWEEN ? AND ?", [start_key, end_key]
    if start_key is not None:
        return "inspection.date_key >= ?", [start_key]
    return "inspection.date_key <= ?", [end_key]


def _case_date_filter_clause(
    start_date: str | None, end_date: str | None
) -> tuple[str, dict[str, str]]:
    """Lakebase cases have no single inspection date: a case is "in range"
    when its relevant date (due date for open cases, close date for closed
    ones) falls within it, using named ``:start_date``/``:end_date``
    parameters (Lakebase's pg8000 ``run`` takes named, not positional, params).
    """
    clauses = []
    params: dict[str, str] = {}
    relevant_date = "COALESCE(closed_at::date, due_date)"
    if start_date:
        clauses.append(f"{relevant_date} >= :start_date")
        params["start_date"] = start_date
    if end_date:
        clauses.append(f"{relevant_date} <= :end_date")
        params["end_date"] = end_date
    return (" AND ".join(clauses) if clauses else "TRUE"), params


def _read_case_status_breakdown(
    start_date: str | None = None, end_date: str | None = None
) -> list[dict[str, Any]]:
    """Case counts for every known state (``kafka.config.STATE_TOPICS``),
    including states with zero matching cases, so callers can render a
    complete, consistent legend instead of only whichever states happen to
    have cases in the selected range."""
    case_date_clause, case_date_params = _case_date_filter_clause(start_date, end_date)
    lakebase = connection.connect_lakebase()
    try:
        rows = lakebase.run(
            f"""
            SELECT status, COUNT(*)
            FROM {CASE_TABLE}
            WHERE {case_date_clause}
            GROUP BY status
            """,
            **case_date_params,
        )
    finally:
        lakebase.close()
    counts = {str(status).upper(): int(count) for status, count in rows}
    return [
        {"status": state, "count": counts.get(state, 0)}
        for state in STATE_TOPICS
    ]


def _read_case_timing(
    start_date: str | None = None, end_date: str | None = None
) -> dict[str, Any]:
    case_date_clause, case_date_params = _case_date_filter_clause(start_date, end_date)
    lakebase = connection.connect_lakebase()
    try:
        rows = lakebase.run(
            f"""
            SELECT
                COUNT(*) FILTER (
                    WHERE LOWER(status) != 'closed' AND due_date < CURRENT_DATE
                ) AS overdue_count,
                AVG(
                    EXTRACT(DAY FROM (closed_at - (due_date - INTERVAL '0 day')))
                ) FILTER (WHERE LOWER(status) = 'closed' AND closed_at IS NOT NULL)
                    AS avg_days_open_to_close
            FROM {CASE_TABLE}
            WHERE {case_date_clause}
            """,
            **case_date_params,
        )
    finally:
        lakebase.close()
    overdue_count, avg_days = rows[0] if rows else (0, None)
    return {
        "overdue_count": int(overdue_count or 0),
        "avg_days_to_close": round(float(avg_days), 1) if avg_days is not None else None,
    }


def _read_violation_breakdown(
    start_date: str | None = None, end_date: str | None = None, limit: int = 10
) -> list[dict[str, Any]]:
    """Most frequently cited violations, by code, across all Gold inspections."""
    date_clause, date_params = _date_filter_clause(start_date, end_date)
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                WITH tiered_violations AS (
                    SELECT
                        violation.violation_code,
                        violation.is_repeat_violation,
                        CASE
                            WHEN LOWER(COALESCE(violation.violation_comments, ''))
                                LIKE '%priority foundation%' THEN 'serious'
                            WHEN LOWER(COALESCE(violation.violation_comments, ''))
                                LIKE '%priority%' THEN 'critical'
                            ELSE 'minor'
                        END AS violation_tier
                    FROM {INSPECTION_VIOLATION_TABLE} AS violation
                    JOIN {INSPECTION_TABLE} AS inspection
                        ON inspection.inspection_id = violation.inspection_id
                    WHERE {date_clause}
                )
                SELECT
                    tiered.violation_code,
                    dimension.violation_description,
                    tiered.violation_tier,
                    COUNT(*) AS citation_count,
                    SUM(CASE WHEN tiered.is_repeat_violation THEN 1 ELSE 0 END)
                        AS repeat_count
                FROM tiered_violations AS tiered
                LEFT JOIN {VIOLATION_TABLE} AS dimension
                    ON dimension.violation_code = tiered.violation_code
                GROUP BY tiered.violation_code, dimension.violation_description,
                    tiered.violation_tier
                ORDER BY citation_count DESC
                LIMIT ?
                """,
                [*date_params, limit],
            )
            rows = cursor.fetchall()
    finally:
        gold.close()
    return [
        {
            "code": int(row[0]),
            "description": row[1] or f"Code {row[0]}",
            "tier": row[2],
            "citation_count": int(row[3]),
            "repeat_count": int(row[4] or 0),
        }
        for row in rows
    ]


def _read_violation_tier_totals(
    start_date: str | None = None, end_date: str | None = None
) -> list[dict[str, Any]]:
    date_clause, date_params = _date_filter_clause(start_date, end_date)
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                WITH tiered_violations AS (
                    SELECT
                        CASE
                            WHEN LOWER(COALESCE(violation.violation_comments, ''))
                                LIKE '%priority foundation%' THEN 'serious'
                            WHEN LOWER(COALESCE(violation.violation_comments, ''))
                                LIKE '%priority%' THEN 'critical'
                            ELSE 'minor'
                        END AS violation_tier
                    FROM {INSPECTION_VIOLATION_TABLE} AS violation
                    JOIN {INSPECTION_TABLE} AS inspection
                        ON inspection.inspection_id = violation.inspection_id
                    WHERE {date_clause}
                )
                SELECT violation_tier, COUNT(*) AS citation_count
                FROM tiered_violations
                GROUP BY violation_tier
                """,
                date_params,
            )
            rows = cursor.fetchall()
    finally:
        gold.close()
    return [{"tier": row[0], "count": int(row[1])} for row in rows]


def _read_top_establishments(
    start_date: str | None = None, end_date: str | None = None, limit: int = 10
) -> list[dict[str, Any]]:
    """Establishments with the most cited violations, most-cited first."""
    date_clause, date_params = _date_filter_clause(start_date, end_date)
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    establishment.establishment_key,
                    establishment.dba_name,
                    establishment.aka_name,
                    establishment.facility_type,
                    COUNT(violation.violation_code) AS violation_count
                FROM {ESTABLISHMENT_TABLE} AS establishment
                JOIN {INSPECTION_TABLE} AS inspection
                    ON inspection.establishment_key = establishment.establishment_key
                LEFT JOIN {INSPECTION_VIOLATION_TABLE} AS violation
                    ON violation.inspection_id = inspection.inspection_id
                WHERE {date_clause}
                GROUP BY establishment.establishment_key, establishment.dba_name,
                    establishment.aka_name, establishment.facility_type
                HAVING COUNT(violation.violation_code) > 0
                ORDER BY violation_count DESC
                LIMIT ?
                """,
                [*date_params, limit],
            )
            rows = cursor.fetchall()
    finally:
        gold.close()
    return [
        {
            "establishment_key": str(row[0]),
            "name": row[1] or row[2] or f"Establishment {row[0]}",
            "facility_type": row[3],
            "violation_count": int(row[4]),
        }
        for row in rows
    ]


def _read_facility_type_breakdown(
    start_date: str | None = None, end_date: str | None = None
) -> list[dict[str, Any]]:
    date_clause, date_params = _date_filter_clause(start_date, end_date)
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    COALESCE(establishment.facility_type, 'Unknown') AS facility_type,
                    COUNT(DISTINCT establishment.establishment_key)
                        AS establishment_count,
                    SUM(
                        CASE WHEN inspection.result = 'Fail' THEN 1 ELSE 0 END
                    ) AS fail_count,
                    COUNT(DISTINCT inspection.inspection_id) AS inspection_count
                FROM {ESTABLISHMENT_TABLE} AS establishment
                JOIN {INSPECTION_TABLE} AS inspection
                    ON inspection.establishment_key = establishment.establishment_key
                WHERE {date_clause}
                GROUP BY establishment.facility_type
                ORDER BY establishment_count DESC
                """,
                date_params,
            )
            rows = cursor.fetchall()
    finally:
        gold.close()
    return [
        {
            "facility_type": row[0],
            "establishment_count": int(row[1]),
            "fail_count": int(row[2] or 0),
            "inspection_count": int(row[3]),
        }
        for row in rows
    ]


def load_analytics(
    start_date: str | None = None, end_date: str | None = None
) -> dict[str, Any]:
    """Aggregate dashboard: case, violation, and establishment statistics.

    ``start_date``/``end_date`` are ISO dates (YYYY-MM-DD) filtering the
    Gold-sourced violation and establishment breakdowns by inspection date,
    and the Lakebase-sourced case status/timing by each case's relevant
    date (due date while open, close date once closed) — a different date
    column than Gold's inspection date, but the same two bounds from the
    caller's point of view.
    """
    case_status = _read_case_status_breakdown(start_date, end_date)
    case_timing = _read_case_timing(start_date, end_date)
    top_violations = _read_violation_breakdown(start_date, end_date)
    violation_tiers = _read_violation_tier_totals(start_date, end_date)
    top_establishments = _read_top_establishments(start_date, end_date)
    facility_types = _read_facility_type_breakdown(start_date, end_date)

    return {
        "case_status_breakdown": case_status,
        "case_timing": case_timing,
        "top_violations": top_violations,
        "violation_tier_totals": violation_tiers,
        "top_establishments": top_establishments,
        "facility_type_breakdown": facility_types,
    }
