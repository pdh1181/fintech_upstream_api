"""
risk_transformer.py
-------------------
Business-layer transformations for risk score and AML alert data.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional
import pandas as pd


def normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().lower() for c in df.columns]
    return df


# ── T-01  Add score tier labels ───────────────────────────────────────────────
def add_score_tier(df: pd.DataFrame) -> pd.DataFrame:
    """Map numeric score_value to LOW/MEDIUM/HIGH tier for any score type."""
    def _tier(row) -> str:
        val = row.get("score_value")
        if pd.isna(val):
            return "UNKNOWN"
        v = float(val)
        score_type = str(row.get("score_type", "")).upper()
        if score_type == "CREDIT":
            # Credit scores 300-850; higher = better
            if v >= 720:
                return "LOW_RISK"
            if v >= 580:
                return "MEDIUM_RISK"
            return "HIGH_RISK"
        # AML / FRAUD: higher = worse
        if v >= 70:
            return "HIGH"
        if v >= 40:
            return "MEDIUM"
        return "LOW"

    df["score_tier"] = df.apply(_tier, axis=1)
    return df


# ── T-02  Add score trend by comparing to previous period ─────────────────────
def add_score_trend(df: pd.DataFrame) -> pd.DataFrame:
    """
    Attach a trend indicator (UP/DOWN/STABLE) using the prev_score_value
    column if available (populated by the service layer via a self-join).
    """
    def _trend(row) -> Optional[str]:
        curr = row.get("score_value")
        prev = row.get("prev_score_value")
        if pd.isna(curr) or pd.isna(prev):
            return None
        delta = float(curr) - float(prev)
        if delta > 2:
            return "UP"
        if delta < -2:
            return "DOWN"
        return "STABLE"

    df["trend"] = df.apply(_trend, axis=1)
    return df


# ── T-03  Add urgency flag for high-risk scores ───────────────────────────────
def add_urgency_flag(df: pd.DataFrame) -> pd.DataFrame:
    """Flag scores that require immediate human review."""
    def _urgent(row) -> bool:
        tier = row.get("score_tier", "")
        score_type = row.get("score_type", "")
        val = row.get("score_value", 0) or 0
        return (
            (score_type in ("AML", "FRAUD") and tier == "HIGH")
            or (score_type == "CREDIT" and tier == "HIGH_RISK" and float(val) < 500)
        )
    df["requires_review"] = df.apply(_urgent, axis=1)
    return df


# ── T-04  Add AML alert risk narrative ───────────────────────────────────────
def add_alert_narrative(df: pd.DataFrame) -> pd.DataFrame:
    """Build a concise narrative for AML alerts for compliance officer queues."""
    parts_map = {
        "structuring_flag": "Possible structuring detected",
        "rapid_round_trips": "Round-trip transfers observed",
        "sanctioned_country": "Sanctioned jurisdiction involved",
        "is_cross_border": "Cross-border activity",
    }
    def _narrative(row) -> str:
        parts = [desc for col, desc in parts_map.items() if row.get(col) is True]
        score = row.get("aml_score", 0)
        parts.insert(0, f"AML score: {score}")
        return ". ".join(parts) + "."
    if "aml_score" in df.columns:
        df["alert_narrative"] = df.apply(_narrative, axis=1)
    return df


# ── T-05  Normalise alert status ──────────────────────────────────────────────
def normalise_alert_status(df: pd.DataFrame) -> pd.DataFrame:
    """Standardise alert_status to the API contract values."""
    valid = {"OPEN", "CLOSED", "ESCALATED", "UNDER_REVIEW"}
    if "alert_status" in df.columns:
        df["alert_status"] = df["alert_status"].apply(
            lambda s: s.upper() if pd.notna(s) and s.upper() in valid else "OPEN"
        )
    return df


# ── T-06  Add escalation_recommended flag ────────────────────────────────────
def add_escalation_flag(df: pd.DataFrame) -> pd.DataFrame:
    """Mark alerts that should auto-escalate based on combined score signals."""
    def _escalate(row) -> bool:
        return (
            row.get("sanctioned_country") is True
            or (row.get("aml_score", 0) or 0) >= 85
            or row.get("rapid_round_trips") is True
        )
    if "aml_score" in df.columns:
        df["escalation_recommended"] = df.apply(_escalate, axis=1)
    return df


# ── T-07  Cast decimal fields ──────────────────────────────────────────────────
def cast_decimal_fields(df: pd.DataFrame) -> pd.DataFrame:
    for col in ["score_value", "transaction_amount_usd", "prev_score_value"]:
        if col in df.columns:
            df[col] = df[col].apply(lambda x: Decimal(str(x)) if pd.notna(x) else None)
    return df


# ── T-08  Drop internal fields ────────────────────────────────────────────────
def drop_internal_fields(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop(columns=[c for c in ["pipeline_name", "pipeline_version"] if c in df.columns])


# ── Pipelines ──────────────────────────────────────────────────────────────────
def transform_risk_scores(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.pipe(normalise_columns)
          .pipe(add_score_tier)
          .pipe(add_score_trend)
          .pipe(add_urgency_flag)
          .pipe(cast_decimal_fields)
          .pipe(drop_internal_fields)
    )


def transform_aml_alerts(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.pipe(normalise_columns)
          .pipe(normalise_alert_status)
          .pipe(add_alert_narrative)
          .pipe(add_escalation_flag)
          .pipe(cast_decimal_fields)
          .pipe(drop_internal_fields)
    )
