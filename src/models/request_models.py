"""
request_models.py  –  Pydantic request/query parameter schemas for the Upstream API.
"""
from __future__ import annotations
from datetime import date
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class PaginationParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=1000)


class DateRangeParams(BaseModel):
    start_date: date
    end_date: date

    @field_validator("end_date")
    @classmethod
    def end_must_be_after_start(cls, v: date, info) -> date:
        if "start_date" in info.data and v < info.data["start_date"]:
            raise ValueError("end_date must be >= start_date")
        return v


class TransactionFilterParams(BaseModel):
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    transaction_type: Optional[str] = None
    status: Optional[str] = None
    branch_id: Optional[str] = None
    currency_code: Optional[str] = None
    min_amount_usd: Optional[float] = Field(None, ge=0)
    max_amount_usd: Optional[float] = Field(None, ge=0)
    is_high_value: Optional[bool] = None
    is_cross_border: Optional[bool] = None
    fraud_risk_tier: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=1000)


class TransactionBatchRequest(BaseModel):
    transaction_ids: List[str] = Field(..., min_length=1, max_length=500)


class RiskScoreFilterParams(BaseModel):
    score_type: Optional[str] = None     # CREDIT | AML | FRAUD
    score_date: Optional[date] = None
    min_score: Optional[float] = Field(None, ge=0, le=100)
    risk_tier: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=1000)


class AmlAlertFilterParams(BaseModel):
    alert_status: Optional[str] = "OPEN"
    min_aml_score: Optional[int] = Field(None, ge=0, le=100)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    sanctioned_country: Optional[bool] = None
    structuring_flag: Optional[bool] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=1000)


class ComplianceFilterParams(BaseModel):
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    filing_status: Optional[str] = None
    branch_id: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=1000)
