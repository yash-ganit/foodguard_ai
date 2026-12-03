"""Shared display formatting helpers."""

from datetime import date, datetime


def _format_risk(label: str | None, level: int | None) -> str:
    normalized_label = (label or "").strip().casefold()
    if normalized_label in {"high", "medium", "low"}:
        return normalized_label.title()

    return {1: "High", 2: "Medium", 3: "Low"}.get(level, "Unknown")


def _format_due_date(value: date | datetime) -> str:
    return value.strftime("%b %d")


def _format_date_key(value: int | None) -> str | None:
    if value is None:
        return None
    return datetime.strptime(str(value), "%Y%m%d").date().isoformat()
