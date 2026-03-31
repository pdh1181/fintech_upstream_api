"""
routers/customers.py  –  Customer endpoints.
"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Query
from src.models.response_models import (
    CustomerBehaviourResponse, CustomerProfileResponse,
    PaginatedResponse, SingleResponse,
)
from src.services.customer_service import CustomerService
from src.utils.auth import get_current_caller

router = APIRouter()


def _svc() -> CustomerService:
    return CustomerService()


@router.get("/{customer_token}/profile", response_model=SingleResponse[CustomerProfileResponse])
async def get_profile(
    customer_token: str,
    caller: str = Depends(get_current_caller),
    service: CustomerService = Depends(_svc),
):
    """Retrieve the Customer 360 profile for a tokenised customer."""
    result = await service.get_profile(customer_token)
    if not result:
        raise HTTPException(status_code=404, detail="Customer not found.")
    return result


@router.get("/{customer_token}/behaviour", response_model=SingleResponse[CustomerBehaviourResponse])
async def get_behaviour(
    customer_token: str,
    caller: str = Depends(get_current_caller),
    service: CustomerService = Depends(_svc),
):
    """12-month behavioural analytics for a customer."""
    result = await service.get_behaviour(customer_token)
    if not result:
        raise HTTPException(status_code=404, detail="Customer not found.")
    return result


@router.get("/segment/{wealth_segment}", response_model=PaginatedResponse[CustomerProfileResponse])
async def list_by_segment(
    wealth_segment: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    caller: str = Depends(get_current_caller),
    service: CustomerService = Depends(_svc),
):
    """List all customers in a given wealth segment, ranked by balance."""
    return await service.list_segment(wealth_segment.upper(), page, page_size)
