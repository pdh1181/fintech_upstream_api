"""
tests/unit/test_transformers.py  –  Unit tests for the upstream transformers.
"""
from __future__ import annotations

import pandas as pd
import pytest
from decimal import Decimal

from src.transformers.transaction_transformer import (
    add_amount_bucket,
    add_external_id,
    add_fraud_risk_tier,
    add_risk_flag_summary,
    add_temporal_labels,
    cast_amounts,
    drop_internal_columns,
    ensure_pan_masking,
    normalise_columns,
    rename_for_api,
)
from src.transformers.customer_transformer import (
    add_churn_risk,
    add_aml_label,
    format_tenure,
    normalise_kyc_tier,
    redact_pii,
)
from src.transformers.risk_transformer import (
    add_alert_narrative,
    add_escalation_flag,
    add_score_tier,
    add_score_trend,
    add_urgency_flag,
    normalise_alert_status,
)


# ── Transaction transformer tests ────────────────────────────────────────────

class TestTransactionTransformer:

    def test_normalise_columns_lowercases(self):
        df = pd.DataFrame({"TXN_ID": [1], " Amount ": [100]})
        result = normalise_columns(df)
        assert list(result.columns) == ["txn_id", "amount"]

    def test_cast_amounts_to_decimal(self):
        df = pd.DataFrame({"transaction_amount_usd": ["1234.5678"], "fx_rate": ["1.2345"]})
        result = cast_amounts(df)
        assert isinstance(result["transaction_amount_usd"].iloc[0], Decimal)
        assert result["transaction_amount_usd"].iloc[0] == Decimal("1234.5678")

    def test_add_fraud_risk_tier_low(self):
        df = pd.DataFrame({"fraud_score": [20.0]})
        assert add_fraud_risk_tier(df)["fraud_risk_tier"].iloc[0] == "LOW"

    def test_add_fraud_risk_tier_medium(self):
        df = pd.DataFrame({"fraud_score": [55.0]})
        assert add_fraud_risk_tier(df)["fraud_risk_tier"].iloc[0] == "MEDIUM"

    def test_add_fraud_risk_tier_high(self):
        df = pd.DataFrame({"fraud_score": [80.0]})
        assert add_fraud_risk_tier(df)["fraud_risk_tier"].iloc[0] == "HIGH"

    def test_add_fraud_risk_tier_missing_column(self):
        df = pd.DataFrame({"other": [1]})
        result = add_fraud_risk_tier(df)
        assert "fraud_risk_tier" in result.columns
        assert result["fraud_risk_tier"].iloc[0] is None

    def test_ensure_pan_masking_masks_long_number(self):
        df = pd.DataFrame({"card_number": ["4111111111111111"]})
        result = ensure_pan_masking(df)
        val = result["card_number"].iloc[0]
        assert val.startswith("*" * 12)
        assert val.endswith("1111")

    def test_ensure_pan_masking_already_masked(self):
        df = pd.DataFrame({"card_number": ["************1234"]})
        result = ensure_pan_masking(df)
        assert result["card_number"].iloc[0] == "************1234"

    def test_add_amount_bucket_micro(self):
        df = pd.DataFrame({"transaction_amount_usd": [50.0]})
        assert add_amount_bucket(df)["amount_bucket"].iloc[0] == "MICRO"

    def test_add_amount_bucket_large(self):
        df = pd.DataFrame({"transaction_amount_usd": [50_000.0]})
        assert add_amount_bucket(df)["amount_bucket"].iloc[0] == "LARGE"

    def test_add_temporal_labels(self):
        df = pd.DataFrame({"transaction_datetime": ["2024-01-15T22:30:00Z"]})
        result = add_temporal_labels(df)
        assert result["hour_of_day"].iloc[0] == 22
        assert result["is_weekend"].iloc[0] is False  # Monday

    def test_add_external_id_is_stable(self):
        df = pd.DataFrame({"transaction_id": ["T123"]})
        r1 = add_external_id(df.copy())["external_id"].iloc[0]
        r2 = add_external_id(df.copy())["external_id"].iloc[0]
        assert r1 == r2
        assert len(r1) == 24

    def test_add_risk_flag_summary(self):
        df = pd.DataFrame([{
            "is_high_value": True, "is_cross_border": True,
            "is_ctr_eligible": False, "is_high_risk_cpty": False, "is_rapid_fire": False,
        }])
        result = add_risk_flag_summary(df)
        flags = result["risk_flags"].iloc[0]
        assert "HIGH_VALUE" in flags
        assert "CROSS_BORDER" in flags

    def test_drop_internal_columns(self):
        df = pd.DataFrame({"transaction_id": ["T1"], "pipeline_name": ["test"], "fraud_score_raw": [30]})
        result = drop_internal_columns(df)
        assert "pipeline_name" not in result.columns
        assert "fraud_score_raw" not in result.columns
        assert "transaction_id" in result.columns

    def test_rename_for_api(self):
        df = pd.DataFrame({"transaction_amount_usd": [100.0]})
        result = rename_for_api(df)
        assert "amount_usd" in result.columns
        assert "transaction_amount_usd" not in result.columns


# ── Customer transformer tests ────────────────────────────────────────────────

class TestCustomerTransformer:

    def test_redact_pii_removes_customer_id(self):
        df = pd.DataFrame({"customer_id": ["C123"], "full_name": ["John Doe"]})
        result = redact_pii(df)
        assert result["customer_id"].iloc[0] == "[REDACTED]"
        assert result["full_name"].iloc[0] == "John Doe"

    def test_redact_pii_masks_unmasked_email(self):
        df = pd.DataFrame({"email_address": ["john.doe@example.com"]})
        result = redact_pii(df)
        assert result["email_address"].iloc[0] == "[REDACTED]"

    def test_redact_pii_keeps_already_masked_email(self):
        df = pd.DataFrame({"email_address": ["jo***@example.com"]})
        result = redact_pii(df)
        assert result["email_address"].iloc[0] == "jo***@example.com"

    def test_format_tenure_years_and_months(self):
        df = pd.DataFrame({"customer_tenure_days": [400]})
        result = format_tenure(df)
        assert result["tenure_label"].iloc[0] == "1y 1m"

    def test_format_tenure_months_only(self):
        df = pd.DataFrame({"customer_tenure_days": [90]})
        result = format_tenure(df)
        assert result["tenure_label"].iloc[0] == "3m"

    def test_normalise_kyc_tier_complete(self):
        df = pd.DataFrame({"kyc_completeness_pct": [100.0]})
        assert normalise_kyc_tier(df)["kyc_tier"].iloc[0] == "COMPLETE"

    def test_normalise_kyc_tier_minimal(self):
        df = pd.DataFrame({"kyc_completeness_pct": [30.0]})
        assert normalise_kyc_tier(df)["kyc_tier"].iloc[0] == "MINIMAL"

    def test_add_aml_label_high(self):
        df = pd.DataFrame({"aml_risk_score": [75.0]})
        assert add_aml_label(df)["aml_risk_label"].iloc[0] == "HIGH"

    def test_add_churn_risk_high(self):
        df = pd.DataFrame([{
            "engagement_score": 10, "active_days_12m": 5, "customer_tenure_days": 800
        }])
        assert add_churn_risk(df)["churn_risk"].iloc[0] == "HIGH"

    def test_add_churn_risk_low(self):
        df = pd.DataFrame([{
            "engagement_score": 80, "active_days_12m": 200, "customer_tenure_days": 1000
        }])
        assert add_churn_risk(df)["churn_risk"].iloc[0] == "LOW"


# ── Risk transformer tests ─────────────────────────────────────────────────────

class TestRiskTransformer:

    def test_add_score_tier_aml_high(self):
        df = pd.DataFrame([{"score_value": 80.0, "score_type": "AML"}])
        assert add_score_tier(df)["score_tier"].iloc[0] == "HIGH"

    def test_add_score_tier_credit_low_risk(self):
        df = pd.DataFrame([{"score_value": 750.0, "score_type": "CREDIT"}])
        assert add_score_tier(df)["score_tier"].iloc[0] == "LOW_RISK"

    def test_add_score_trend_up(self):
        df = pd.DataFrame([{"score_value": 70.0, "prev_score_value": 60.0}])
        assert add_score_trend(df)["trend"].iloc[0] == "UP"

    def test_add_score_trend_stable(self):
        df = pd.DataFrame([{"score_value": 70.0, "prev_score_value": 70.5}])
        assert add_score_trend(df)["trend"].iloc[0] == "STABLE"

    def test_add_score_trend_no_prev(self):
        df = pd.DataFrame([{"score_value": 70.0, "prev_score_value": None}])
        assert add_score_trend(df)["trend"].iloc[0] is None

    def test_add_urgency_flag_high_aml(self):
        df = pd.DataFrame([{"score_tier": "HIGH", "score_type": "AML", "score_value": 80.0}])
        assert add_urgency_flag(df)["requires_review"].iloc[0] is True

    def test_add_urgency_flag_low_credit(self):
        df = pd.DataFrame([{"score_tier": "LOW_RISK", "score_type": "CREDIT", "score_value": 750.0}])
        assert add_urgency_flag(df)["requires_review"].iloc[0] is False

    def test_normalise_alert_status_valid(self):
        df = pd.DataFrame({"alert_status": ["open"]})
        assert normalise_alert_status(df)["alert_status"].iloc[0] == "OPEN"

    def test_normalise_alert_status_unknown_defaults_to_open(self):
        df = pd.DataFrame({"alert_status": ["WEIRD_STATUS"]})
        assert normalise_alert_status(df)["alert_status"].iloc[0] == "OPEN"

    def test_add_escalation_flag_sanctioned(self):
        df = pd.DataFrame([{
            "sanctioned_country": True, "aml_score": 50, "rapid_round_trips": False
        }])
        assert add_escalation_flag(df)["escalation_recommended"].iloc[0] is True

    def test_add_escalation_flag_not_triggered(self):
        df = pd.DataFrame([{
            "sanctioned_country": False, "aml_score": 30, "rapid_round_trips": False
        }])
        assert add_escalation_flag(df)["escalation_recommended"].iloc[0] is False

    def test_add_alert_narrative_includes_score(self):
        df = pd.DataFrame([{
            "aml_score": 85, "structuring_flag": True,
            "rapid_round_trips": False, "sanctioned_country": False, "is_cross_border": False,
        }])
        narrative = add_alert_narrative(df)["alert_narrative"].iloc[0]
        assert "85" in narrative
        assert "structuring" in narrative.lower()
