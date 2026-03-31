"""
transaction_transformer.py
---------------------------
Business-layer transformations applied to raw lakehouse data
before it is serialised into API responses.
Each function takes a pandas DataFrame and returns a transformed DataFrame.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Optional

import pandas as pd


# ── T-01  Normalise column casing ─────────────────────────────────────────────
def normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Lowercase all column names and strip whitespace."""
    df.columns = [c.strip().lower() for c in df.columns]
    return df


# ── T-02  Cast monetary amounts to Decimal ────────────────────────────────────
def cast_amounts(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure all USD amount columns are Decimal for precision."""
    for col in ["transaction_amount_usd", "fx_rate"]:
        if col in df.columns:
            df[col] = df[col].apply(lambda x: Decimal(str(x)) if pd.notna(x) else None)
    return df


# ── T-03  Derive fraud_risk_tier from fraud_score ─────────────────────────────
def add_fraud_risk_tier(df: pd.DataFrame) -> pd.DataFrame:
    """Map numeric fraud_score to a categorical tier string."""
    if "fraud_score" not in df.columns:
        df["fraud_risk_tier"] = None
        return df

    def _tier(score: Optional[float]) -> Optional[str]:
        if pd.isna(score):
            return None
        if score >= 70:
            return "HIGH"
        if score >= 40:
            return "MEDIUM"
        return "LOW"

    df["fraud_risk_tier"] = df["fraud_score"].apply(_tier)
    return df


# ── T-04  Mask any residual raw card numbers ──────────────────────────────────
def ensure_pan_masking(df: pd.DataFrame) -> pd.DataFrame:
    """
    Safety net: if card_number somehow reached this layer unmasked,
    mask it before serialisation. This should have happened in PySpark,
    but we enforce it at the API boundary too.
    """
    if "card_number" not in df.columns:
        return df
    df["card_number"] = df["card_number"].apply(
        lambda v: f"{'*' * 12}{str(v)[-4:]}" if pd.notna(v) and len(str(v)) > 4 else v
    )
    return df


# ── T-05  Add amount_bucket for analytics ────────────────────────────────────
def add_amount_bucket(df: pd.DataFrame) -> pd.DataFrame:
    """Bin transaction amounts into labelled buckets."""
    def _bucket(amount) -> str:
        if pd.isna(amount):
            return "UNKNOWN"
        amt = float(amount)
        if amt < 100:
            return "MICRO"
        if amt < 1_000:
            return "SMALL"
        if amt < 10_000:
            return "MEDIUM"
        if amt < 100_000:
            return "LARGE"
        return "VERY_LARGE"

    df["amount_bucket"] = df["transaction_amount_usd"].apply(_bucket)
    return df


# ── T-06  Enrich with day-of-week and hour label ──────────────────────────────
def add_temporal_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Add human-readable temporal features for downstream analytics."""
    if "transaction_datetime" not in df.columns:
        return df
    dt = pd.to_datetime(df["transaction_datetime"], utc=True)
    df["day_of_week_label"] = dt.dt.day_name()
    df["hour_of_day"] = dt.dt.hour
    df["is_weekend"] = dt.dt.dayofweek >= 5
    return df


# ── T-07  Compute a stable external-facing transaction hash ──────────────────
def add_external_id(df: pd.DataFrame) -> pd.DataFrame:
    """
    Derive a stable, opaque external_id for each transaction
    that downstream systems can use as a safe idempotency key.
    """
    if "transaction_id" not in df.columns:
        return df
    df["external_id"] = df["transaction_id"].apply(
        lambda tid: hashlib.sha256(f"upstream-txn-{tid}".encode()).hexdigest()[:24]
    )
    return df


# ── T-08  Flatten boolean risk flags to a summary string ─────────────────────
def add_risk_flag_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Build a comma-separated risk flags string for quick human review."""
    flag_cols = {
        "is_high_value": "HIGH_VALUE",
        "is_cross_border": "CROSS_BORDER",
        "is_ctr_eligible": "CTR",
        "is_high_risk_cpty": "HIGH_RISK_CPTY",
        "is_rapid_fire": "RAPID_FIRE",
    }
    def _flags(row) -> str:
        return ",".join(
            label for col, label in flag_cols.items()
            if col in row.index and row[col] is True
        )
    df["risk_flags"] = df.apply(_flags, axis=1)
    return df


# ── T-09  Drop internal pipeline columns not for external consumption ─────────
INTERNAL_COLUMNS = [
    "ingestion_timestamp", "pipeline_name", "pipeline_version",
    "fraud_score_raw", "aml_score_raw", "rolling_mean_30d",
    "rolling_std_30d", "row_num",
]

def drop_internal_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Remove columns that are internal pipeline artefacts."""
    to_drop = [c for c in INTERNAL_COLUMNS if c in df.columns]
    return df.drop(columns=to_drop)


# ── T-10  Rename amount column for clean API contract ─────────────────────────
def rename_for_api(df: pd.DataFrame) -> pd.DataFrame:
    """Rename internal column names to clean API-facing names."""
    rename_map = {
        "transaction_amount_usd": "amount_usd",
        "source_account_id": "source_account_id",   # kept as-is (explicit)
    }
    return df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})


# ── Pipeline: compose all transformations ─────────────────────────────────────
def transform_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the full transformation chain and return a response-ready DataFrame."""
    return (
        df.pipe(normalise_columns)
          .pipe(cast_amounts)
          .pipe(add_fraud_risk_tier)
          .pipe(ensure_pan_masking)
          .pipe(add_amount_bucket)
          .pipe(add_temporal_labels)
          .pipe(add_external_id)
          .pipe(add_risk_flag_summary)
          .pipe(drop_internal_columns)
          .pipe(rename_for_api)
    )
