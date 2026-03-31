"""
routers/risk.py  –  Risk score and AML alert endpoints.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, Query
from src.models.request_models import AmlAlertFilterParams, RiskScoreFilterParams
from src.models.response_models import AmlAlertResponse, PaginatedResponse, RiskScoreResponse
from src.services.risk_service import RiskService
from src.utils.auth import get_current_caller

router = APIRouter()


def _svc() -> RiskService:
    return RiskService()


@router.get("/scores", response_model=PaginatedResponse[RiskScoreResponse])
async def list_risk_scores(
    score_type: Optional[str] = Query(None, description="CREDIT | AML | FRAUD"),
    score_date: Optional[str] = Query(None),
    min_score: Optional[float] = Query(None, ge=0, le=100),
    risk_tier: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    caller: str = Depends(get_current_caller),
    service: RiskService = Depends(_svc),
):
    """Paginated risk scores for all customers."""
    filters = RiskScoreFilterParams(
        score_type=score_type, score_date=score_date,
        min_score=min_score, risk_tier=risk_tier,
        page=page, page_size=page_size,
    )
    return await service.list_risk_scores(filters)


@router.get("/alerts/aml", response_model=PaginatedResponse[AmlAlertResponse])
async def list_aml_alerts(
    alert_status: Optional[str] = Query("OPEN"),
    min_aml_score: Optional[int] = Query(None, ge=0, le=100),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    sanctioned_country: Optional[bool] = Query(None),
    structuring_flag: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    caller: str = Depends(get_current_caller),
    service: RiskService = Depends(_svc),
):
    """Open AML alerts from the risk scoring pipeline."""
    filters = AmlAlertFilterParams(
        alert_status=alert_status, min_aml_score=min_aml_score,
        start_date=start_date, end_date=end_date,
        sanctioned_country=sanctioned_country, structuring_flag=structuring_flag,
        page=page, page_size=page_size,
    )
    return await service.list_aml_alerts(filters)
