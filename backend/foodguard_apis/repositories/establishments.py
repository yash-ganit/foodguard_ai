"""Gold establishment, inspection, and violation reads."""

import logging
from typing import Any

from . import connection
from .connection import (
    CASE_CHECKLIST_TABLE,
    CASE_TABLE,
    CHECKLIST_TABLE,
    ESTABLISHMENT_TABLE,
    INSPECTION_TABLE,
    INSPECTION_VIOLATION_TABLE,
    VIOLATION_TABLE,
    VISIT_TABLE,
)
from .formatting import _format_date_key, _format_risk

logger = logging.getLogger(__name__)


def verify_gold_tables() -> None:
    logger.info("Verifying Databricks Gold tables")
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {ESTABLISHMENT_TABLE} LIMIT 0")
            cursor.execute(f"SELECT * FROM {INSPECTION_TABLE} LIMIT 0")
    finally:
        gold.close()
    logger.info("Databricks Gold tables are available")


def inspection_exists(inspection_id: int) -> bool:
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"SELECT 1 FROM {INSPECTION_TABLE} WHERE inspection_id = ? LIMIT 1",
                [inspection_id],
            )
            return cursor.fetchone() is not None
    finally:
        gold.close()


def establishment_key_for_inspection(inspection_id: int) -> int | None:
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT establishment_key
                FROM {INSPECTION_TABLE}
                WHERE inspection_id = ?
                """,
                [int(inspection_id)],
            )
            result = cursor.fetchone()
    finally:
        gold.close()
    return int(result[0]) if result else None


def read_gold_inspections(
    inspection_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not inspection_ids:
        return {}

    placeholders = ", ".join("?" for _ in inspection_ids)
    query = f"""
    SELECT
        inspection.inspection_id,
        establishment.establishment_key,
        establishment.dba_name,
        establishment.aka_name,
        establishment.address,
        establishment.city,
        establishment.state,
        establishment.zip,
        inspection.risk_level,
        inspection.risk_label
    FROM {INSPECTION_TABLE} AS inspection
    JOIN {ESTABLISHMENT_TABLE} AS establishment
        ON establishment.establishment_key = inspection.establishment_key
    WHERE inspection.inspection_id IN ({placeholders})
    """

    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(query, inspection_ids)
            columns = [column[0] for column in cursor.description]
            return {
                int(row[0]): dict(zip(columns, row))
                for row in cursor.fetchall()
            }
    finally:
        gold.close()


def list_facility_types() -> list[str]:
    """Distinct, non-empty facility types for populating a filter control."""
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT DISTINCT facility_type
                FROM {ESTABLISHMENT_TABLE}
                WHERE facility_type IS NOT NULL AND facility_type != ''
                ORDER BY facility_type
                """
            )
            return [row[0] for row in cursor.fetchall()]
    finally:
        gold.close()


def search_gold_establishments(
    limit: int,
    offset: int,
    query: str = "",
    facility_type: str | None = None,
    since_date: str | None = None,
) -> dict[str, Any]:
    """List or search Gold establishments.

    With no ``query``, returns establishments ordered by most recent
    inspection date first — a useful default listing rather than requiring
    a search term. ``facility_type`` and ``since_date`` (an ISO date;
    matches establishments whose latest inspection is on or after it)
    narrow either the default listing or a text search.
    """
    search_term = query.strip().lower()
    search_parameters: list[Any] = []
    where_clause = "TRUE"
    if search_term:
        search_fields = [
            "establishment.dba_name",
            "establishment.aka_name",
            "establishment.license_no",
            "establishment.address",
            "establishment.city",
            "CAST(establishment.establishment_key AS STRING)",
        ]
        where_clause = " OR ".join(
            f"instr(lower(COALESCE({field}, '')), ?) > 0"
            for field in search_fields
        )
        search_parameters = [search_term] * len(search_fields)
    if facility_type:
        where_clause = f"({where_clause}) AND establishment.facility_type = ?"
        search_parameters.append(facility_type)

    since_date_key = int(since_date.replace("-", "")) if since_date else None
    date_filter_clause = "TRUE"
    date_filter_parameters: list[Any] = []
    if since_date_key is not None:
        date_filter_clause = "inspection.date_key >= ?"
        date_filter_parameters = [since_date_key]

    # Order by name when searching by text (most relevant match first is a
    # name match); order by most recent inspection first for the default
    # listing, so a clean search box still shows the freshest activity.
    order_by_clause = (
        "COALESCE(establishment.dba_name, establishment.aka_name), "
        "establishment.establishment_key"
        if search_term
        else "inspection.date_key DESC, establishment.establishment_key"
    )
    query_text = f"""
    WITH matching_establishments AS (
        SELECT
            establishment_key,
            license_no,
            dba_name,
            aka_name,
            facility_type,
            address,
            city,
            state,
            zip
        FROM {ESTABLISHMENT_TABLE} AS establishment
        WHERE {where_clause}
    ),
    inspection_summary AS (
        SELECT
            inspection.establishment_key,
            inspection.date_key,
            inspection.risk_level,
            inspection.risk_label,
            inspection.result,
            COUNT(*) OVER (
                PARTITION BY inspection.establishment_key
            ) AS inspection_count,
            ROW_NUMBER() OVER (
                PARTITION BY inspection.establishment_key
                ORDER BY inspection.date_key DESC, inspection.inspection_id DESC
            ) AS row_number
        FROM {INSPECTION_TABLE} AS inspection
        JOIN matching_establishments AS establishment
            ON establishment.establishment_key = inspection.establishment_key
    ),
    latest_inspection AS (
        SELECT establishment_key, date_key, risk_level, risk_label, result,
            inspection_count
        FROM inspection_summary
        WHERE row_number = 1
    )
    SELECT
        establishment.establishment_key,
        establishment.license_no,
        establishment.dba_name,
        establishment.aka_name,
        establishment.facility_type,
        establishment.address,
        establishment.city,
        establishment.state,
        establishment.zip,
        inspection.date_key,
        inspection.risk_level,
        inspection.risk_label,
        inspection.result,
        COALESCE(inspection.inspection_count, 0) AS inspection_count
    FROM matching_establishments AS establishment
    LEFT JOIN latest_inspection AS inspection
        ON inspection.establishment_key = establishment.establishment_key
    WHERE {date_filter_clause}
    ORDER BY {order_by_clause}
    LIMIT ? OFFSET ?
    """
    parameters = [
        *search_parameters,
        *date_filter_parameters,
        limit + 1,
        offset,
    ]

    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(query_text, parameters)
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        gold.close()

    has_more = len(rows) > limit
    establishments = []
    for row in rows[:limit]:
        establishments.append(_establishment_search_record(row))

    return {"establishments": establishments, "has_more": has_more}


def _establishment_search_record(row: dict[str, Any]) -> dict[str, Any]:
    name = row["dba_name"] or row["aka_name"]
    return {
        "establishment_key": str(row["establishment_key"]),
        "license_no": (
            str(row["license_no"]) if row["license_no"] is not None else None
        ),
        "name": name or f"Establishment {row['establishment_key']}",
        "facility_type": row["facility_type"],
        "address": ", ".join(
            str(part).strip()
            for part in (
                row["address"],
                row["city"],
                row["state"],
                row["zip"],
            )
            if part
        ),
        "last_inspection_date": _format_date_key(row["date_key"]),
        "risk": _format_risk(row["risk_label"], row["risk_level"]),
        "latest_result": row["result"],
        "inspection_count": int(row["inspection_count"]),
    }


def _case_links_for_inspections(
    inspection_ids: list[int],
) -> dict[int, tuple[str | None, str | None]]:
    case_links: dict[int, tuple[str | None, str | None]] = {}
    if not inspection_ids:
        return case_links
    parameters = {
        f"inspection_id_{index}": int(inspection_id)
        for index, inspection_id in enumerate(inspection_ids)
    }
    placeholders = ", ".join(f":{name}" for name in parameters)
    lakebase = connection.connect_lakebase()
    try:
        case_rows = lakebase.run(
            f"""
            SELECT inspection_id, case_id, status
            FROM {CASE_TABLE}
            WHERE inspection_id IN ({placeholders})
            """,
            **parameters,
        )
        case_links = {
            int(inspection_id): (case_id, status)
            for inspection_id, case_id, status in case_rows
        }
    finally:
        lakebase.close()
    return case_links


def read_establishment_inspections(establishment_key: int) -> list[dict[str, Any]]:
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    inspection.inspection_id,
                    inspection.date_key,
                    inspection.inspection_type,
                    inspection.risk_level,
                    inspection.risk_label,
                    inspection.result,
                    inspection.violation_count,
                    inspection.critical_count
                FROM {INSPECTION_TABLE} AS inspection
                WHERE inspection.establishment_key = ?
                ORDER BY inspection.date_key DESC, inspection.inspection_id DESC
                """,
                [establishment_key],
            )
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        gold.close()

    case_links = _case_links_for_inspections(
        [int(row["inspection_id"]) for row in rows]
    )

    inspections = []
    for row in rows:
        case_id, case_status = case_links.get(
            int(row["inspection_id"]),
            (None, None),
        )
        inspections.append(
            {
                "inspection_id": int(row["inspection_id"]),
                "date": _format_date_key(row["date_key"]),
                "inspection_type": row["inspection_type"],
                "risk": _format_risk(row["risk_label"], row["risk_level"]),
                "result": row["result"],
                "violation_count": row["violation_count"] or 0,
                "critical_count": row["critical_count"] or 0,
                "case_id": case_id,
                "case_status": case_status,
            }
        )
    return inspections


def read_inspection_violations(
    inspection_id: int,
) -> list[dict[str, Any]] | None:
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    inspection.inspection_id,
                    violation.violation_code,
                    dimension.violation_description,
                    violation.violation_comments,
                    CASE
                        WHEN LOWER(COALESCE(violation.violation_comments, ''))
                            LIKE '%priority foundation%' THEN 'serious'
                        WHEN LOWER(COALESCE(violation.violation_comments, ''))
                            LIKE '%priority%' THEN 'critical'
                        ELSE 'minor'
                    END AS violation_tier,
                    violation.is_repeat_violation
                FROM {INSPECTION_TABLE} AS inspection
                LEFT JOIN {INSPECTION_VIOLATION_TABLE} AS violation
                    ON violation.inspection_id = inspection.inspection_id
                LEFT JOIN {VIOLATION_TABLE} AS dimension
                    ON dimension.violation_code = violation.violation_code
                WHERE inspection.inspection_id = ?
                ORDER BY violation.violation_seq
                """,
                [inspection_id],
            )
            rows = cursor.fetchall()
    finally:
        gold.close()

    if not rows:
        return None
    return [
        {
            "code": int(row[1]),
            "description": row[2] or "",
            "comments": row[3] or "",
            "tier": row[4],
            "repeat": bool(row[5]),
        }
        for row in rows
        if row[1] is not None
    ]


def _gold_context_rows(establishment_key: int) -> list[tuple[Any, ...]]:
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    inspection.inspection_id,
                    inspection.date_key,
                    inspection.inspection_type,
                    inspection.risk_level,
                    inspection.risk_label,
                    inspection.result,
                    inspection.violation_count,
                    inspection.critical_count,
                    violation.violation_code,
                    dimension.violation_description,
                    violation.violation_comments,
                    CASE
                        WHEN LOWER(COALESCE(violation.violation_comments, ''))
                            LIKE '%priority foundation%' THEN 'serious'
                        WHEN LOWER(COALESCE(violation.violation_comments, ''))
                            LIKE '%priority%' THEN 'critical'
                        ELSE 'minor'
                    END AS violation_tier,
                    violation.is_repeat_violation
                FROM {INSPECTION_TABLE} AS inspection
                LEFT JOIN {INSPECTION_VIOLATION_TABLE} AS violation
                    ON violation.inspection_id = inspection.inspection_id
                LEFT JOIN {VIOLATION_TABLE} AS dimension
                    ON dimension.violation_code = violation.violation_code
                WHERE inspection.establishment_key = ?
                ORDER BY inspection.date_key DESC, inspection.inspection_id DESC,
                    violation.violation_seq
                """,
                [establishment_key],
            )
            return cursor.fetchall()
    finally:
        gold.close()


def _read_lakebase_case_history(
    inspection_ids: list[int],
) -> tuple[list[tuple], list[tuple], list[tuple]]:
    inspection_parameters = {
        f"inspection_id_{index}": inspection_id
        for index, inspection_id in enumerate(inspection_ids)
    }
    inspection_placeholders = ", ".join(
        f":{name}" for name in inspection_parameters
    )
    lakebase = connection.connect_lakebase()
    try:
        case_rows = lakebase.run(
            f"""
            SELECT case_id, inspection_id, status, inspector, due_date
            FROM {CASE_TABLE}
            WHERE inspection_id IN ({inspection_placeholders})
            """,
            **inspection_parameters,
        )
        case_ids = [row[0] for row in case_rows]

        case_checklists: list[tuple] = []
        visit_rows: list[tuple] = []
        if case_ids:
            case_parameters = {
                f"case_id_{index}": case_id
                for index, case_id in enumerate(case_ids)
            }
            case_placeholders = ", ".join(
                f":{name}" for name in case_parameters
            )
            case_checklists = lakebase.run(
                f"""
                SELECT case_id, position, finding, corrective_action,
                    suggested_by_ai, inspector_verified
                FROM {CASE_CHECKLIST_TABLE}
                WHERE case_id IN ({case_placeholders})
                ORDER BY case_id, position
                """,
                **case_parameters,
            )
            visit_rows = lakebase.run(
                f"""
                SELECT visit.visit_id, visit.case_id, visit.visit_type,
                    visit.visit_date, visit.status, visit.observations,
                    visit.submitted_at, item.position, item.finding,
                    item.corrective_action, item.status, item.observations,
                    item.verified_by, item.verified_at
                FROM {VISIT_TABLE} AS visit
                LEFT JOIN {CHECKLIST_TABLE} AS item
                    ON item.visit_id = visit.visit_id
                WHERE visit.case_id IN ({case_placeholders})
                ORDER BY visit.case_id, visit.visit_date, visit.created_at,
                    item.position
                """,
                **case_parameters,
            )
    finally:
        lakebase.close()
    return case_rows, case_checklists, visit_rows


def _gold_similar_establishments(
    establishment_key: int,
    limit: int,
) -> list[dict[str, Any]]:
    gold = connection.connect_gold()
    try:
        with gold.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT establishment_key, dba_name, aka_name, facility_type,
                    zip, city
                FROM {ESTABLISHMENT_TABLE}
                WHERE establishment_key = ?
                """,
                [establishment_key],
            )
            row = cursor.fetchone()
            if row is None:
                return []
            facility_type, zip_code, city = row[3], row[4], row[5]

            cursor.execute(
                f"""
                SELECT establishment_key, dba_name, aka_name, facility_type,
                    zip, city
                FROM {ESTABLISHMENT_TABLE}
                WHERE facility_type = ?
                    AND establishment_key != ?
                ORDER BY
                    CASE WHEN zip = ? THEN 0 ELSE 1 END,
                    CASE WHEN city = ? THEN 0 ELSE 1 END
                LIMIT ?
                """,
                [facility_type, establishment_key, zip_code, city, limit],
            )
            peer_rows = cursor.fetchall()

            results = []
            for peer_row in peer_rows:
                peer_key = int(peer_row[0])
                cursor.execute(
                    f"""
                    SELECT
                        violation.violation_code,
                        dimension.violation_description,
                        violation.violation_comments,
                        CASE
                            WHEN LOWER(COALESCE(violation.violation_comments, ''))
                                LIKE '%priority foundation%' THEN 'serious'
                            WHEN LOWER(COALESCE(violation.violation_comments, ''))
                                LIKE '%priority%' THEN 'critical'
                            ELSE 'minor'
                        END AS violation_tier,
                        violation.is_repeat_violation
                    FROM {INSPECTION_TABLE} AS inspection
                    JOIN {INSPECTION_VIOLATION_TABLE} AS violation
                        ON violation.inspection_id = inspection.inspection_id
                    LEFT JOIN {VIOLATION_TABLE} AS dimension
                        ON dimension.violation_code = violation.violation_code
                    WHERE inspection.establishment_key = ?
                    ORDER BY inspection.date_key DESC
                    LIMIT 10
                    """,
                    [peer_key],
                )
                violation_rows = cursor.fetchall()
                results.append(
                    {
                        "establishment_key": peer_key,
                        "name": peer_row[1] or peer_row[2],
                        "facility_type": peer_row[3],
                        "same_zip": peer_row[4] == zip_code,
                        "same_city": peer_row[5] == city,
                        "violations": [
                            {
                                "code": item[0],
                                "description": item[1] or "",
                                "comments": item[2] or "",
                                "tier": item[3],
                                "repeat": bool(item[4]),
                            }
                            for item in violation_rows
                            if item[0] is not None
                        ],
                    }
                )
            return results
    finally:
        gold.close()


def read_similar_establishment_context(
    establishment_key: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Peer establishments of the same facility type, nearest first.

    Ranks candidates by same zip code, then same city, so results are a
    proximity-ordered approximation without needing real geocoordinates.
    Read-only secondary context: never persisted, never shown as this
    establishment's own history.
    """
    return _gold_similar_establishments(establishment_key, limit)


def _safe_similar_establishment_context(
    establishment_key: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Best-effort wrapper so a peer-lookup failure never breaks the
    primary establishment context read (own history is the strongest,
    required signal; peer data is a secondary enrichment)."""
    try:
        return read_similar_establishment_context(establishment_key, limit)
    except Exception:
        logger.exception(
            "Could not load similar establishments establishment_key=%s",
            establishment_key,
        )
        return []


def read_establishment_checklist_context(
    establishment_key: int,
) -> dict[str, Any] | None:
    rows = _gold_context_rows(establishment_key)

    if not rows:
        return None

    inspections: dict[int, dict[str, Any]] = {}
    violations = []
    history_context = []
    for row in rows:
        inspection_id = int(row[0])
        if inspection_id not in inspections:
            inspection = {
                "inspection_id": inspection_id,
                "date": _format_date_key(row[1]),
                "inspection_type": row[2],
                "risk": _format_risk(row[4], row[3]),
                "result": row[5],
                "violation_count": row[6] or 0,
                "critical_count": row[7] or 0,
            }
            inspections[inspection_id] = inspection
            history_context.append(
                {"record_type": "gold_inspection", **inspection}
            )

        if row[8] is None:
            continue
        violation = {
            "inspection_id": inspection_id,
            "date": _format_date_key(row[1]),
            "inspection_type": row[2],
            "result": row[5],
            "code": int(row[8]),
            "description": row[9] or "",
            "comments": row[10] or "",
            "tier": row[11],
            "repeat": bool(row[12]),
        }
        violations.append(violation)
        history_context.append({"record_type": "gold_violation", **violation})

    case_rows, case_checklists, visit_rows = _read_lakebase_case_history(
        list(inspections)
    )

    history_context.extend(
        {
            "record_type": "case",
            "case_id": row[0],
            "inspection_id": int(row[1]),
            "status": row[2],
            "inspector": row[3],
            "due_date": row[4].isoformat(),
        }
        for row in case_rows
    )

    history_context.extend(
        {
            "record_type": "case_checklist",
            "case_id": row[0],
            "position": row[1],
            "finding": row[2],
            "corrective_action": row[3],
            "suggested_by_ai": row[4],
            "inspector_verified": row[5],
        }
        for row in case_checklists
    )
    history_context.extend(
        {
            "record_type": ("visit_checklist_item" if row[7] is not None else "visit"),
            "visit_id": row[0],
            "case_id": row[1],
            "visit_type": row[2],
            "visit_date": row[3].isoformat(),
            "visit_status": row[4],
            "visit_observations": row[5],
            "submitted_at": row[6].isoformat() if row[6] else None,
            "position": row[7],
            "finding": row[8],
            "corrective_action": row[9],
            "result": row[10],
            "observations": row[11],
            "verified_by": row[12],
            "verified_at": row[13].isoformat() if row[13] else None,
        }
        for row in visit_rows
    )
    has_case_checklist_context = bool(case_checklists) or any(
        row[7] is not None for row in visit_rows
    )
    similar_establishments = _safe_similar_establishment_context(establishment_key)

    return {
        "establishment_key": establishment_key,
        "violations": violations,
        "history_context": history_context,
        "has_case_checklist_context": has_case_checklist_context,
        "similar_establishments": similar_establishments,
    }
