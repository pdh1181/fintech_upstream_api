"""
routers/compliance.py  –  CTR and SAR reporting endpoints.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, Query
from src.models.request_models import ComplianceFilterParams
from src.models.response_models import CtrReportResponse, PaginatedResponse, SarCandidateResponse
from src.services.compliance_service import ComplianceService
from src.utils.auth import get_current_caller

router = APIRouter()


def _svc() -> ComplianceService:
    return ComplianceService()


@router.get("/ctr", response_model=PaginatedResponse[CtrReportResponse])
async def list_ctr(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    filing_status: Optional[str] = Query(None),
    branch_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    caller: str = Depends(get_current_caller),
    service: ComplianceService = Depends(_svc),
):
    """Currency Transaction Reports (FinCEN Form 112)."""
    filters = ComplianceFilterParams(
        start_date=start_date, end_date=end_date,
        filing_status=filing_status, branch_id=branch_id,
        page=page, page_size=page_size,
    )
    return await service.list_ctr(filters)


@router.get("/sar", response_model=PaginatedResponse[SarCandidateResponse])
async def list_sar(
    filing_status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    caller: str = Depends(get_current_caller),
    service: ComplianceService = Depends(_svc),
):
    """Suspicious Activity Report candidates."""
    filters = ComplianceFilterParams(
        filing_status=filing_status, page=page, page_size=page_size,
    )
    return await service.list_sar(filters)
