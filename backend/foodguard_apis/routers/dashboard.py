"""Dashboard endpoint."""

from fastapi import APIRouter
from repositories import load_dashboard
from schemas import DashboardData

router = APIRouter(tags=["dashboard"])


@router.get("/api/dashboard", response_model=DashboardData)
def read_dashboard() -> dict:
    return load_dashboard()
