"""
response_models.py  –  Pydantic response schemas emitted by the Upstream API.
These are the contracts that downstream consumers depend on.
"""
from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


# ── Envelope ───────────────────────────────────────────────────────────────────

class Meta(BaseModel):
    page: int
    page_size: int
    total_records: int
    total_pages: int
    process_date: Optional[str] = None
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class PaginatedResponse(BaseModel, Generic[T]):
    data: List[T]
    meta: Meta


class SingleResponse(BaseModel, Generic[T]):
    data: T
    generated_at: datetime = Field(default_factory=datetime.utcnow)


# ── Transaction ────────────────────────────────────────────────────────────────

class TransactionResponse(BaseModel):
    transaction_id: str
    transaction_datetime: datetime
    transaction_date: date
    transaction_type: str
    status: str
    amount_usd: Decimal = Field(decimal_places=4)
    currency_code: str
    fx_rate: Optional[Decimal] = None
    source_account_id: str
    target_account_id: Optional[str] = None
    counterparty_id: Optional[str] = None
    branch_id: Optional[str] = None
    customer_token: Optional[str] = None
    card_number: Optional[str] = None       # always masked (****1234)
    is_high_value: bool
    is_cross_border: bool
    is_ctr_eligible: bool
    fraud_risk_tier: Optional[str] = None
    process_date: date

    class Config:
        from_attributes = True


class DailySummaryResponse(BaseModel):
    summary_date: date
    branch_id: Optional[str]
    transaction_type: str
    currency_code: str
    txn_count: int
    total_amount_usd: Decimal
    avg_amount_usd: Decimal
    max_amount_usd: Decimal
    high_value_count: int
    ctr_eligible_count: int


class TransactionBatchResponse(BaseModel):
    found: List[TransactionResponse]
    not_found: List[str]


# ── Customer ───────────────────────────────────────────────────────────────────

class CustomerProfileResponse(BaseModel):
    customer_token: str
    full_name: str
    age_bucket: str
    country_of_residence: str
    nationality: Optional[str]
    total_accounts: int
    product_diversity: int
    active_accounts: int
    customer_tenure_days: int
    wealth_segment: str
    clv_tier: str
    kyc_completeness_pct: Decimal
    requires_edd: bool
    credit_score: Optional[Decimal]
    aml_risk_score: Optional[Decimal]
    engagement_score: Decimal
    segment_rank: Optional[int]
    snapshot_date: date


class CustomerBehaviourResponse(BaseModel):
    customer_token: str
    period_days: int
    txn_count: int
    txn_volume_usd: Decimal
    avg_txn_usd: Decimal
    max_txn_usd: Decimal
    active_days: int
    cross_border_count: int
    high_value_count: int
    dominant_txn_type: Optional[str]
    estimated_annual_revenue_usd: Decimal


# ── Risk ───────────────────────────────────────────────────────────────────────

class RiskScoreResponse(BaseModel):
    customer_token: str
    score_type: str           # CREDIT | AML | FRAUD
    score_value: Decimal
    score_tier: str           # LOW | MEDIUM | HIGH
    score_date: date
    trend: Optional[str] = None   # UP | DOWN | STABLE


class AmlAlertResponse(BaseModel):
    alert_id: str
    transaction_id: str
    customer_token: str
    transaction_amount_usd: Decimal
    transaction_datetime: datetime
    aml_score: int
    aml_risk_tier: str
    fraud_score: Optional[int]
    structuring_flag: bool
    rapid_round_trips: bool
    sanctioned_country: bool
    is_cross_border: bool
    counterparty_country: Optional[str]
    alert_status: str
    score_explanation: Optional[str]
    created_at: datetime


# ── Compliance ────────────────────────────────────────────────────────────────

class CtrReportResponse(BaseModel):
    filing_reference: str
    customer_token: str
    full_name: str
    branch_id: Optional[str]
    report_date: date
    total_cash_in_usd: Optional[Decimal]
    total_cash_out_usd: Optional[Decimal]
    total_cash_usd: Decimal
    transaction_count: int
    filing_status: str
    filing_deadline: date
    institution_name: str


class SarCandidateResponse(BaseModel):
    filing_reference: str
    customer_token: str
    full_name: Optional[str]
    sar_typology: str
    sar_priority_score: Decimal
    alert_count: int
    total_flagged_usd: Decimal
    max_aml_score: int
    structuring_alert_count: int
    sanctioned_country_count: int
    round_trip_count: int
    earliest_suspicious_activity: datetime
    latest_suspicious_activity: datetime
    filing_deadline_30d: date
    deadline_urgency: str
    submission_status: str


# ── Health ────────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    checks: dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
