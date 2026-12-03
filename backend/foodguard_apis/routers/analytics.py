"""Analytics endpoint: aggregate stats on cases, violations, and establishments."""

from fastapi import APIRouter
from repositories import load_analytics
from schemas import AnalyticsData

router = APIRouter(tags=["analytics"])


@router.get("/api/analytics", response_model=AnalyticsData)
def read_analytics(start_date: str | None = None, end_date: str | None = None) -> dict:
    """``start_date``/``end_date`` are optional ISO dates (YYYY-MM-DD)
    filtering the violation and establishment breakdowns by inspection date.
    """
    return load_analytics(start_date, end_date)
