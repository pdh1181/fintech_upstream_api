"""
routers/transactions.py  –  Transaction endpoints for the Upstream API.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from src.models.request_models import TransactionBatchRequest, TransactionFilterParams
from src.models.response_models import (
    DailySummaryResponse, PaginatedResponse, SingleResponse,
    TransactionBatchResponse, TransactionResponse,
)
from src.services.transaction_service import TransactionService
from src.utils.auth import get_current_caller

router = APIRouter()


def _get_service() -> TransactionService:
    return TransactionService()


@router.get("", response_model=PaginatedResponse[TransactionResponse])
async def list_transactions(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    transaction_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    branch_id: Optional[str] = Query(None),
    currency_code: Optional[str] = Query(None),
    min_amount_usd: Optional[float] = Query(None, ge=0),
    max_amount_usd: Optional[float] = Query(None, ge=0),
    is_high_value: Optional[bool] = Query(None),
    is_cross_border: Optional[bool] = Query(None),
    fraud_risk_tier: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    caller: str = Depends(get_current_caller),
    service: TransactionService = Depends(_get_service),
):
    """Paginated list of curated transactions with optional filters."""
    filters = TransactionFilterParams(
        start_date=start_date, end_date=end_date, transaction_type=transaction_type,
        status=status, branch_id=branch_id, currency_code=currency_code,
        min_amount_usd=min_amount_usd, max_amount_usd=max_amount_usd,
        is_high_value=is_high_value, is_cross_border=is_cross_border,
        fraud_risk_tier=fraud_risk_tier, page=page, page_size=page_size,
    )
    return await service.list_transactions(filters)


@router.get("/summary/daily", response_model=list[DailySummaryResponse])
async def daily_summary(
    process_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    caller: str = Depends(get_current_caller),
    service: TransactionService = Depends(_get_service),
):
    """Branch-level daily transaction aggregates."""
    return await service.get_daily_summary(process_date)


@router.get("/{transaction_id}", response_model=SingleResponse[TransactionResponse])
async def get_transaction(
    transaction_id: str,
    caller: str = Depends(get_current_caller),
    service: TransactionService = Depends(_get_service),
):
    """Fetch a single transaction by ID."""
    result = await service.get_transaction(transaction_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Transaction {transaction_id} not found.")
    return result


@router.post("/batch", response_model=TransactionBatchResponse)
async def batch_lookup(
    body: TransactionBatchRequest,
    caller: str = Depends(get_current_caller),
    service: TransactionService = Depends(_get_service),
):
    """Bulk transaction lookup by list of IDs (max 500)."""
    return await service.batch_lookup(body)
