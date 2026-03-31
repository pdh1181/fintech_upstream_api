"""
tests/integration/test_api_routes.py
-------------------------------------
Integration tests for the Upstream API using FastAPI's TestClient
and mocked lakehouse / cache layers.  No real DB or Athena needed.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

# ── App factory ───────────────────────────────────────────────────────────────
# We patch heavy dependencies before importing the app so no real connections
# are attempted during test collection.

MOCK_API_KEY = "test-integration-key"


@pytest.fixture(scope="module")
def client():
    with (
        patch("src.config.settings.Settings.api_keys", new=[MOCK_API_KEY]),
        patch("src.utils.db.LakehouseClient.query") as mock_query,
        patch("src.utils.db.LakehouseClient.count") as mock_count,
        patch("src.utils.cache.cache_get", return_value=None),
        patch("src.utils.cache.cache_set", return_value=None),
    ):
        mock_count.return_value = 2
        mock_query.return_value = _sample_txn_df()

        from src.api.main import create_app
        app = create_app()
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c, mock_query, mock_count


def _auth_headers() -> dict:
    return {"X-API-Key": MOCK_API_KEY}


def _sample_txn_df() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "transaction_id": "T001",
            "txn_id": "T001",
            "transaction_datetime": datetime(2024, 1, 15, 10, 30),
            "transaction_date": date(2024, 1, 15),
            "transaction_type": "DEBIT",
            "status": "SETTLED",
            "transaction_amount_usd": Decimal("5000.00"),
            "amount_usd": Decimal("5000.00"),
            "currency_code": "USD",
            "fx_rate": Decimal("1.0"),
            "source_account_id": "ACC001",
            "target_account_id": None,
            "counterparty_id": "CPT001",
            "branch_id": "BR01",
            "customer_token": "tok_abc123",
            "card_number": "************1234",
            "is_high_value": False,
            "is_cross_border": False,
            "is_ctr_eligible": False,
            "fraud_score": 15.0,
            "is_high_risk_cpty": False,
            "is_rapid_fire": False,
            "process_date": date(2024, 1, 15),
            "ingestion_timestamp": datetime(2024, 1, 15, 11, 0),
            "pipeline_name": "transaction_pipeline",
            "pipeline_version": "1.0.0",
        }
    ])


# ── Health ────────────────────────────────────────────────────────────────────

class TestHealthEndpoint:

    def test_health_returns_200(self, client):
        c, *_ = client
        with patch("src.api.routers.health.get_lakehouse") as mock_lh:
            mock_lh.return_value.query.return_value = pd.DataFrame({"alive": [1]})
            resp = c.get("/health")
        assert resp.status_code == 200

    def test_ready_always_200(self, client):
        c, *_ = client
        resp = c.get("/ready")
        assert resp.status_code == 200
        assert resp.json()["ready"] is True


# ── Authentication ────────────────────────────────────────────────────────────

class TestAuthentication:

    def test_no_api_key_returns_401(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions")
        assert resp.status_code == 401

    def test_wrong_api_key_returns_401(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions", headers={"X-API-Key": "wrong-key"})
        assert resp.status_code == 401

    def test_valid_api_key_passes(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions", headers=_auth_headers())
        assert resp.status_code == 200


# ── Transactions ──────────────────────────────────────────────────────────────

class TestTransactionEndpoints:

    def test_list_transactions_returns_paginated_shape(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions", headers=_auth_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert "meta" in body
        assert isinstance(body["data"], list)

    def test_list_transactions_meta_fields(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions?page=1&page_size=10", headers=_auth_headers())
        meta = resp.json()["meta"]
        assert "page" in meta
        assert "page_size" in meta
        assert "total_records" in meta
        assert "total_pages" in meta
        assert meta["page"] == 1
        assert meta["page_size"] == 10

    def test_transaction_record_shape(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions", headers=_auth_headers())
        records = resp.json()["data"]
        if records:
            r = records[0]
            assert "transaction_id" in r
            assert "amount_usd" in r
            assert "transaction_type" in r
            assert "status" in r
            # PAN must always be masked
            if r.get("card_number"):
                assert r["card_number"].startswith("*")

    def test_list_transactions_filter_by_status(self, client):
        c, mock_query, _ = client
        resp = c.get("/v1/transactions?status=SETTLED", headers=_auth_headers())
        assert resp.status_code == 200

    def test_list_transactions_filter_by_is_high_value(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions?is_high_value=true", headers=_auth_headers())
        assert resp.status_code == 200

    def test_list_transactions_pagination_params_validated(self, client):
        c, *_ = client
        # page_size > 1000 should fail validation
        resp = c.get("/v1/transactions?page_size=9999", headers=_auth_headers())
        assert resp.status_code == 422

    def test_get_single_transaction_found(self, client):
        c, mock_query, _ = client
        mock_query.return_value = _sample_txn_df()
        resp = c.get("/v1/transactions/T001", headers=_auth_headers())
        assert resp.status_code == 200
        assert resp.json()["data"]["transaction_id"] == "T001"

    def test_get_single_transaction_not_found(self, client):
        c, mock_query, _ = client
        mock_query.return_value = pd.DataFrame()
        resp = c.get("/v1/transactions/NONEXISTENT", headers=_auth_headers())
        assert resp.status_code == 404

    def test_batch_lookup_returns_found_and_not_found(self, client):
        c, mock_query, _ = client
        mock_query.return_value = _sample_txn_df()
        resp = c.post(
            "/v1/transactions/batch",
            json={"transaction_ids": ["T001", "MISSING"]},
            headers=_auth_headers(),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "found" in body
        assert "not_found" in body
        assert "MISSING" in body["not_found"]

    def test_batch_lookup_empty_list_rejected(self, client):
        c, *_ = client
        resp = c.post(
            "/v1/transactions/batch",
            json={"transaction_ids": []},
            headers=_auth_headers(),
        )
        assert resp.status_code == 422

    def test_daily_summary_endpoint(self, client):
        c, mock_query, _ = client
        mock_query.return_value = pd.DataFrame([{
            "summary_date": date(2024, 1, 15),
            "branch_id": "BR01",
            "transaction_type": "DEBIT",
            "currency_code": "USD",
            "txn_count": 100,
            "total_amount_usd": Decimal("500000"),
            "avg_amount_usd": Decimal("5000"),
            "max_amount_usd": Decimal("50000"),
            "high_value_count": 5,
            "ctr_eligible_count": 2,
        }])
        resp = c.get("/v1/transactions/summary/daily?process_date=2024-01-15", headers=_auth_headers())
        assert resp.status_code == 200


# ── Customers ─────────────────────────────────────────────────────────────────

class TestCustomerEndpoints:

    def _customer_df(self) -> pd.DataFrame:
        return pd.DataFrame([{
            "customer_token": "tok_abc123",
            "full_name": "John Doe",
            "age_years": 42,
            "age_bucket": "35-49",
            "country_of_residence": "US",
            "nationality": "US",
            "total_accounts": 3,
            "product_diversity": 3,
            "active_accounts": 3,
            "customer_tenure_days": 1200,
            "total_balance_usd": Decimal("150000"),
            "txn_count_12m": 120,
            "txn_volume_usd_12m": Decimal("200000"),
            "avg_txn_usd_12m": Decimal("1666"),
            "max_txn_usd_12m": Decimal("15000"),
            "active_days_12m": 200,
            "cross_border_txn_count_12m": 10,
            "high_value_txn_count_12m": 5,
            "wealth_segment": "PREMIER",
            "clv_tier": "GOLD",
            "kyc_completeness_pct": Decimal("95"),
            "requires_edd": False,
            "credit_score": Decimal("720"),
            "aml_risk_score": Decimal("20"),
            "engagement_score": Decimal("72"),
            "segment_rank": 5,
            "snapshot_date": date(2024, 1, 15),
            "estimated_annual_revenue_usd": Decimal("600"),
            "is_pep": False,
            "email_address": "jo***@example.com",
            "tax_id": "***-**-6789",
        }])

    def test_get_customer_profile(self, client):
        c, mock_query, _ = client
        mock_query.return_value = self._customer_df()
        resp = c.get("/v1/customers/tok_abc123/profile", headers=_auth_headers())
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["customer_token"] == "tok_abc123"
        assert data["wealth_segment"] == "PREMIER"

    def test_get_customer_profile_not_found(self, client):
        c, mock_query, _ = client
        mock_query.return_value = pd.DataFrame()
        resp = c.get("/v1/customers/GHOST_TOKEN/profile", headers=_auth_headers())
        assert resp.status_code == 404

    def test_get_customer_behaviour(self, client):
        c, mock_query, _ = client
        mock_query.return_value = self._customer_df()
        resp = c.get("/v1/customers/tok_abc123/behaviour", headers=_auth_headers())
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert "txn_count" in data
        assert "txn_volume_usd" in data

    def test_list_by_segment(self, client):
        c, mock_query, mock_count = client
        mock_query.return_value = self._customer_df()
        mock_count.return_value = 1
        resp = c.get("/v1/customers/segment/PREMIER", headers=_auth_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert "meta" in body


# ── Risk ──────────────────────────────────────────────────────────────────────

class TestRiskEndpoints:

    def _risk_df(self) -> pd.DataFrame:
        return pd.DataFrame([{
            "customer_token": "tok_abc123",
            "score_type": "AML",
            "score_value": Decimal("65"),
            "score_date": date(2024, 1, 15),
            "prev_score_value": Decimal("60"),
        }])

    def _alert_df(self) -> pd.DataFrame:
        return pd.DataFrame([{
            "transaction_id": "A001",
            "alert_id": "A001",
            "customer_token": "tok_abc123",
            "transaction_amount_usd": Decimal("15000"),
            "transaction_datetime": datetime(2024, 1, 15, 10, 0),
            "aml_score": 75,
            "aml_risk_tier": "HIGH",
            "fraud_score": 40,
            "structuring_flag": False,
            "rapid_round_trips": True,
            "sanctioned_country": False,
            "is_cross_border": True,
            "counterparty_country": "MX",
            "alert_status": "OPEN",
            "score_explanation": "Round-trip transfers",
            "created_at": datetime(2024, 1, 15, 11, 0),
        }])

    def test_list_risk_scores(self, client):
        c, mock_query, mock_count = client
        mock_query.return_value = self._risk_df()
        mock_count.return_value = 1
        resp = c.get("/v1/risk/scores", headers=_auth_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        if body["data"]:
            r = body["data"][0]
            assert "score_type" in r
            assert "score_value" in r
            assert "score_tier" in r

    def test_list_risk_scores_filter_by_type(self, client):
        c, mock_query, mock_count = client
        mock_query.return_value = self._risk_df()
        mock_count.return_value = 1
        resp = c.get("/v1/risk/scores?score_type=AML", headers=_auth_headers())
        assert resp.status_code == 200

    def test_list_aml_alerts(self, client):
        c, mock_query, mock_count = client
        mock_query.return_value = self._alert_df()
        mock_count.return_value = 1
        resp = c.get("/v1/risk/alerts/aml", headers=_auth_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body

    def test_aml_alert_min_score_filter(self, client):
        c, *_ = client
        resp = c.get("/v1/risk/alerts/aml?min_aml_score=200", headers=_auth_headers())
        # score > 100 should fail validation
        assert resp.status_code == 422


# ── Compliance ────────────────────────────────────────────────────────────────

class TestComplianceEndpoints:

    def _ctr_df(self) -> pd.DataFrame:
        return pd.DataFrame([{
            "filing_reference": "CTR-20240115-001",
            "customer_token": "tok_abc123",
            "full_name": "John Doe",
            "branch_id": "BR01",
            "report_date": date(2024, 1, 15),
            "total_cash_in_usd": Decimal("12000"),
            "total_cash_out_usd": None,
            "total_cash_usd": Decimal("12000"),
            "transaction_count": 1,
            "filing_status": "PENDING",
            "filing_deadline": date(2024, 1, 30),
            "institution_name": "FinTech Bank NA",
            "process_date": date(2024, 1, 15),
        }])

    def test_list_ctr_reports(self, client):
        c, mock_query, mock_count = client
        mock_query.return_value = self._ctr_df()
        mock_count.return_value = 1
        resp = c.get("/v1/compliance/ctr", headers=_auth_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        if body["data"]:
            assert "filing_reference" in body["data"][0]
            assert "total_cash_usd" in body["data"][0]

    def test_list_sar_candidates(self, client):
        c, mock_query, mock_count = client
        mock_query.return_value = pd.DataFrame([{
            "filing_reference": "SAR-20240115-001",
            "customer_token": "tok_abc123",
            "full_name": "John Doe",
            "sar_typology": "STRUCTURING",
            "sar_priority_score": Decimal("75"),
            "alert_count": 3,
            "total_flagged_usd": Decimal("28000"),
            "max_aml_score": 82,
            "structuring_alert_count": 3,
            "sanctioned_country_count": 0,
            "round_trip_count": 0,
            "earliest_suspicious_activity": datetime(2024, 1, 10),
            "latest_suspicious_activity": datetime(2024, 1, 15),
            "filing_deadline_30d": date(2024, 2, 9),
            "deadline_urgency": "NORMAL",
            "submission_status": "DRAFT",
        }])
        mock_count.return_value = 1
        resp = c.get("/v1/compliance/sar", headers=_auth_headers())
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body


# ── Response contract: PII must never appear unmasked ─────────────────────────

class TestPIIPolicy:

    def test_customer_id_never_in_transaction_response(self, client):
        c, *_ = client
        resp = c.get("/v1/transactions", headers=_auth_headers())
        body = resp.json()
        for record in body.get("data", []):
            assert "customer_id" not in record, "Raw customer_id must not appear in API responses"

    def test_card_number_always_masked(self, client):
        c, mock_query, _ = client
        df = _sample_txn_df()
        df["card_number"] = "4111111111111111"   # Inject unmasked PAN
        mock_query.return_value = df
        resp = c.get("/v1/transactions", headers=_auth_headers())
        for record in resp.json().get("data", []):
            if record.get("card_number"):
                assert not record["card_number"].replace("*", "").replace(" ", "").isdigit() \
                    or record["card_number"].startswith("*"), \
                    "PAN must be masked in all API responses"

    def test_ssn_never_in_customer_response(self, client):
        c, mock_query, _ = client
        mock_query.return_value = pd.DataFrame([{
            "customer_token": "tok_abc123", "ssn": "123-45-6789",
            "full_name": "Jane Doe", "wealth_segment": "RETAIL",
        }])
        resp = c.get("/v1/customers/tok_abc123/profile", headers=_auth_headers())
        if resp.status_code == 200:
            body = str(resp.json())
            assert "123-45-6789" not in body, "Raw SSN must never appear in API response"
