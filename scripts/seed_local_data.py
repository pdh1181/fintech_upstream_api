"""
scripts/seed_local_data.py
--------------------------
Generates realistic mock Parquet files under ./data/ so the DuckDB
fallback in LakehouseClient can serve the API during local development
without any AWS credentials or Athena access.

Usage:
    python scripts/seed_local_data.py
"""
from __future__ import annotations

import os
import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

BRANCHES = [f"BR0{i}" for i in range(1, 6)]
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CAD"]
TXN_TYPES = ["DEBIT", "CREDIT", "TRANSFER", "FEE", "INTEREST"]
STATUSES = ["SETTLED", "PENDING", "FAILED"]
WEALTH_SEGS = ["PRIVATE_BANKING", "PREMIER", "AFFLUENT", "RETAIL"]


def _rand_date(days_back: int = 30) -> date:
    return date.today() - timedelta(days=random.randint(0, days_back))


def _rand_dt(days_back: int = 30) -> datetime:
    d = _rand_date(days_back)
    return datetime(d.year, d.month, d.day, random.randint(0, 23), random.randint(0, 59), tzinfo=timezone.utc)


def generate_transactions(n: int = 500) -> pd.DataFrame:
    records = []
    for i in range(n):
        dt = _rand_dt()
        amt = round(random.expovariate(1 / 5000) + 10, 2)
        records.append({
            "transaction_id": f"T{i:06d}",
            "transaction_datetime": dt,
            "transaction_date": dt.date(),
            "transaction_type": random.choice(TXN_TYPES),
            "status": random.choices(STATUSES, weights=[0.85, 0.10, 0.05])[0],
            "transaction_amount_usd": amt,
            "amount_usd": amt,
            "currency_code": random.choices(CURRENCIES, weights=[0.7, 0.1, 0.1, 0.05, 0.05])[0],
            "fx_rate": 1.0,
            "source_account_id": f"ACC{random.randint(1, 50):04d}",
            "target_account_id": f"ACC{random.randint(1, 50):04d}" if random.random() > 0.3 else None,
            "counterparty_id": f"CPT{random.randint(1, 20):04d}",
            "customer_token": f"tok_{random.randint(1, 100):06d}",
            "branch_id": random.choice(BRANCHES),
            "card_number": "************" + str(random.randint(1000, 9999)),
            "is_high_value": amt >= 10_000,
            "is_cross_border": random.random() < 0.15,
            "is_ctr_eligible": amt >= 10_000,
            "is_high_risk_cpty": random.random() < 0.05,
            "is_rapid_fire": random.random() < 0.03,
            "fraud_score": round(random.betavariate(1.5, 8) * 100, 2),
            "process_date": dt.date(),
            "pipeline_name": "transaction_pipeline",
            "pipeline_version": "1.0.0",
            "ingestion_timestamp": datetime.now(timezone.utc),
        })
    return pd.DataFrame(records)


def generate_customers(n: int = 100) -> pd.DataFrame:
    records = []
    for i in range(1, n + 1):
        seg = random.choices(WEALTH_SEGS, weights=[0.02, 0.08, 0.20, 0.70])[0]
        balance = {
            "PRIVATE_BANKING": random.uniform(1_000_000, 10_000_000),
            "PREMIER": random.uniform(100_000, 999_999),
            "AFFLUENT": random.uniform(25_000, 99_999),
            "RETAIL": random.uniform(500, 24_999),
        }[seg]
        records.append({
            "customer_token": f"tok_{i:06d}",
            "full_name": f"Customer {i}",
            "age_years": random.randint(22, 75),
            "age_bucket": "35-49",
            "country_of_residence": random.choice(["US", "UK", "CA", "DE", "FR"]),
            "nationality": "US",
            "total_accounts": random.randint(1, 5),
            "product_diversity": random.randint(1, 4),
            "active_accounts": random.randint(1, 3),
            "customer_tenure_days": random.randint(30, 5000),
            "total_balance_usd": round(balance, 2),
            "txn_count_12m": random.randint(10, 500),
            "txn_volume_usd_12m": round(random.uniform(5_000, 500_000), 2),
            "avg_txn_usd_12m": round(random.uniform(100, 5_000), 2),
            "max_txn_usd_12m": round(random.uniform(5_000, 50_000), 2),
            "active_days_12m": random.randint(10, 300),
            "cross_border_txn_count_12m": random.randint(0, 20),
            "high_value_txn_count_12m": random.randint(0, 10),
            "credit_score": round(random.gauss(680, 80), 0),
            "aml_risk_score": round(random.betavariate(1.5, 8) * 100, 2),
            "wealth_segment": seg,
            "clv_tier": random.choice(["PLATINUM", "GOLD", "SILVER", "BRONZE"]),
            "kyc_completeness_pct": round(random.uniform(70, 100), 2),
            "requires_edd": random.random() < 0.05,
            "estimated_annual_revenue_usd": round(random.uniform(50, 5_000), 2),
            "engagement_score": round(random.uniform(20, 100), 2),
            "segment_rank": i,
            "snapshot_date": date.today(),
            "is_pep": random.random() < 0.02,
            "email_address": f"user{i}***@example.com",
            "tax_id": "***-**-" + str(random.randint(1000, 9999)),
            "pipeline_name": "customer_360",
            "pipeline_version": "1.0.0",
        })
    return pd.DataFrame(records)


def generate_risk_scores(customers_df: pd.DataFrame) -> pd.DataFrame:
    records = []
    today = date.today()
    for _, row in customers_df.iterrows():
        for score_type in ["AML", "CREDIT", "FRAUD"]:
            val = (
                row["aml_risk_score"] if score_type == "AML"
                else row["credit_score"] if score_type == "CREDIT"
                else round(random.betavariate(1.5, 8) * 100, 2)
            )
            records.append({
                "customer_token": row["customer_token"],
                "score_type": score_type,
                "score_value": round(float(val), 2),
                "score_date": today,
                "prev_score_value": round(float(val) + random.uniform(-5, 5), 2),
                "created_at": datetime.now(timezone.utc),
            })
    return pd.DataFrame(records)


def generate_aml_alerts(transactions_df: pd.DataFrame, n: int = 30) -> pd.DataFrame:
    high_risk = transactions_df[transactions_df["fraud_score"] >= 50].head(n)
    if high_risk.empty:
        return pd.DataFrame()
    alerts = high_risk[[
        "transaction_id", "customer_token", "transaction_amount_usd",
        "transaction_datetime", "is_cross_border",
    ]].copy()
    alerts.rename(columns={"transaction_id": "alert_id"}, inplace=True)
    alerts["transaction_id"] = alerts["alert_id"]
    alerts["aml_score"] = [random.randint(60, 95) for _ in range(len(alerts))]
    alerts["aml_risk_tier"] = alerts["aml_score"].apply(lambda s: "HIGH" if s >= 70 else "MEDIUM")
    alerts["fraud_score"] = [random.randint(40, 80) for _ in range(len(alerts))]
    alerts["structuring_flag"] = [random.random() < 0.2 for _ in range(len(alerts))]
    alerts["rapid_round_trips"] = [random.random() < 0.15 for _ in range(len(alerts))]
    alerts["sanctioned_country"] = [random.random() < 0.05 for _ in range(len(alerts))]
    alerts["counterparty_country"] = [random.choice(["US", "MX", "CN", "RU", "DE"]) for _ in range(len(alerts))]
    alerts["alert_status"] = "OPEN"
    alerts["score_explanation"] = "Mock alert for local dev"
    alerts["created_at"] = datetime.now(timezone.utc)
    return alerts


if __name__ == "__main__":
    print("Generating mock data for local development...")

    txn_df = generate_transactions(500)
    txn_df.to_parquet(DATA_DIR / "curated_fin_transactions.parquet", index=False)
    print(f"  ✓ {len(txn_df)} transactions → data/curated_fin_transactions.parquet")

    cust_df = generate_customers(100)
    cust_df.to_parquet(DATA_DIR / "curated_fin_customer_360.parquet", index=False)
    print(f"  ✓ {len(cust_df)} customers → data/curated_fin_customer_360.parquet")

    risk_df = generate_risk_scores(cust_df)
    risk_df.to_parquet(DATA_DIR / "curated_fin_risk_scores.parquet", index=False)
    print(f"  ✓ {len(risk_df)} risk scores → data/curated_fin_risk_scores.parquet")

    alert_df = generate_aml_alerts(txn_df)
    if not alert_df.empty:
        alert_df.to_parquet(DATA_DIR / "analytics_fin_aml_alerts.parquet", index=False)
        print(f"  ✓ {len(alert_df)} AML alerts → data/analytics_fin_aml_alerts.parquet")

    print("\nDone. Run `make run` to start the API with this mock data.")
