"""
customer_transformer.py
-----------------------
Business-layer transformations for Customer 360 and behavioural data.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional
import pandas as pd


# ── T-01  Normalise columns ────────────────────────────────────────────────────
def normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().lower() for c in df.columns]
    return df


# ── T-02  Redact residual PII at API boundary ─────────────────────────────────
def redact_pii(df: pd.DataFrame) -> pd.DataFrame:
    """Final safety net: ensure raw PII never leaves the service."""
    pii_exact = ["customer_id", "tax_id_raw", "ssn", "passport_number"]
    for col in pii_exact:
        if col in df.columns:
            df[col] = "[REDACTED]"
    # Email: only masked form should reach here, but double-check
    if "email_address" in df.columns:
        df["email_address"] = df["email_address"].apply(
            lambda e: e if pd.isna(e) or "@" not in str(e) or "***" in str(e) else "[REDACTED]"
        )
    return df


# ── T-03  Derive CLV tier label with description ──────────────────────────────
def enrich_clv_tier(df: pd.DataFrame) -> pd.DataFrame:
    """Add a human-readable CLV description alongside the tier code."""
    descriptions = {
        "PLATINUM": "Top 1% by revenue — dedicated relationship manager",
        "GOLD": "High-value — priority service queue",
        "SILVER": "Mid-value — standard service",
        "BRONZE": "Entry-level — digital-first service",
    }
    if "clv_tier" in df.columns:
        df["clv_tier_description"] = df["clv_tier"].map(descriptions)
    return df


# ── T-04  Compute churn risk indicator ───────────────────────────────────────
def add_churn_risk(df: pd.DataFrame) -> pd.DataFrame:
    """
    Heuristic churn risk: low engagement + long tenure + no recent transactions.
    """
    def _churn(row) -> str:
        eng = row.get("engagement_score", 50)
        inactive = row.get("active_days_12m", 30)
        tenure = row.get("customer_tenure_days", 365)
        if eng < 20 and inactive < 10 and tenure > 365:
            return "HIGH"
        if eng < 40 and inactive < 30:
            return "MEDIUM"
        return "LOW"
    df["churn_risk"] = df.apply(_churn, axis=1)
    return df


# ── T-05  Derive product gap opportunities ───────────────────────────────────
def add_product_gaps(df: pd.DataFrame) -> pd.DataFrame:
    """
    Identify missing product types relative to the customer's wealth segment.
    Returns a list of recommended product categories.
    """
    segment_expected = {
        "PRIVATE_BANKING": {"SAVINGS", "CHECKING", "INVESTMENT", "MORTGAGE", "CREDIT_CARD"},
        "PREMIER": {"SAVINGS", "CHECKING", "INVESTMENT", "CREDIT_CARD"},
        "AFFLUENT": {"SAVINGS", "CHECKING", "CREDIT_CARD"},
        "RETAIL": {"SAVINGS", "CHECKING"},
    }
    # product_types_held is a comma-separated string from the lakehouse
    def _gaps(row) -> str:
        segment = row.get("wealth_segment", "RETAIL")
        held_raw = row.get("product_types_held", "")
        held = set(str(held_raw).split(",")) if held_raw else set()
        expected = segment_expected.get(segment, set())
        return ",".join(sorted(expected - held))

    df["product_gap_recommendations"] = df.apply(_gaps, axis=1)
    return df


# ── T-06  Format tenure as human-readable string ──────────────────────────────
def format_tenure(df: pd.DataFrame) -> pd.DataFrame:
    def _fmt(days) -> Optional[str]:
        if pd.isna(days):
            return None
        d = int(days)
        years, remainder = divmod(d, 365)
        months = remainder // 30
        if years and months:
            return f"{years}y {months}m"
        if years:
            return f"{years}y"
        return f"{months}m"

    if "customer_tenure_days" in df.columns:
        df["tenure_label"] = df["customer_tenure_days"].apply(_fmt)
    return df


# ── T-07  Normalise KYC status into a simple tier ────────────────────────────
def normalise_kyc_tier(df: pd.DataFrame) -> pd.DataFrame:
    def _tier(pct) -> str:
        if pd.isna(pct):
            return "UNKNOWN"
        p = float(pct)
        if p >= 95:
            return "COMPLETE"
        if p >= 70:
            return "SUBSTANTIAL"
        if p >= 40:
            return "PARTIAL"
        return "MINIMAL"

    if "kyc_completeness_pct" in df.columns:
        df["kyc_tier"] = df["kyc_completeness_pct"].apply(_tier)
    return df


# ── T-08  Add AML risk label ──────────────────────────────────────────────────
def add_aml_label(df: pd.DataFrame) -> pd.DataFrame:
    def _label(score) -> Optional[str]:
        if pd.isna(score):
            return None
        s = float(score)
        if s >= 70:
            return "HIGH"
        if s >= 40:
            return "MEDIUM"
        return "LOW"

    if "aml_risk_score" in df.columns:
        df["aml_risk_label"] = df["aml_risk_score"].apply(_label)
    return df


# ── T-09  Drop operational/internal fields ────────────────────────────────────
INTERNAL_FIELDS = [
    "pipeline_name", "pipeline_version", "created_at",
    "oldest_account_open_date", "dormant_accounts",
]

def drop_internal_fields(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop(columns=[c for c in INTERNAL_FIELDS if c in df.columns])


# ── T-10  Cast decimal fields ──────────────────────────────────────────────────
def cast_decimal_fields(df: pd.DataFrame) -> pd.DataFrame:
    decimal_cols = [
        "total_balance_usd", "avg_txn_usd_12m", "txn_volume_usd_12m",
        "estimated_annual_revenue_usd", "kyc_completeness_pct",
        "credit_score", "aml_risk_score", "engagement_score",
    ]
    for col in decimal_cols:
        if col in df.columns:
            df[col] = df[col].apply(lambda x: Decimal(str(x)) if pd.notna(x) else None)
    return df


# ── Pipeline ───────────────────────────────────────────────────────────────────
def transform_customer_profile(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.pipe(normalise_columns)
          .pipe(redact_pii)
          .pipe(enrich_clv_tier)
          .pipe(add_churn_risk)
          .pipe(add_product_gaps)
          .pipe(format_tenure)
          .pipe(normalise_kyc_tier)
          .pipe(add_aml_label)
          .pipe(drop_internal_fields)
          .pipe(cast_decimal_fields)
    )
