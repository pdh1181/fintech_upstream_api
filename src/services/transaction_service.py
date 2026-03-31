"""
transaction_service.py  –  Business logic layer for transaction endpoints.
Queries the lakehouse, applies transformations, handles caching and pagination.
"""
from __future__ import annotations

import math
from typing import Optional

import pandas as pd
import structlog

from src.config.settings import get_settings
from src.models.request_models import TransactionBatchRequest, TransactionFilterParams
from src.models.response_models import (
    DailySummaryResponse,
    Meta,
    PaginatedResponse,
    SingleResponse,
    TransactionBatchResponse,
    TransactionResponse,
)
from src.transformers.transaction_transformer import transform_transactions
from src.utils.cache import cache_get, cache_set
from src.utils.db import get_lakehouse

log = structlog.get_logger(__name__)
settings = get_settings()


def _build_where(f: TransactionFilterParams) -> str:
    clauses = []
    if f.start_date:
        clauses.append(f"transaction_date >= DATE '{f.start_date}'")
    if f.end_date:
        clauses.append(f"transaction_date <= DATE '{f.end_date}'")
    if f.transaction_type:
        clauses.append(f"transaction_type = '{f.transaction_type.upper()}'")
    if f.status:
        clauses.append(f"status = '{f.status.upper()}'")
    if f.branch_id:
        clauses.append(f"branch_id = '{f.branch_id}'")
    if f.currency_code:
        clauses.append(f"currency_code = '{f.currency_code.upper()}'")
    if f.min_amount_usd is not None:
        clauses.append(f"transaction_amount_usd >= {f.min_amount_usd}")
    if f.max_amount_usd is not None:
        clauses.append(f"transaction_amount_usd <= {f.max_amount_usd}")
    if f.is_high_value is not None:
        clauses.append(f"is_high_value = {str(f.is_high_value).lower()}")
    if f.is_cross_border is not None:
        clauses.append(f"is_cross_border = {str(f.is_cross_border).lower()}")
    return " AND ".join(clauses) if clauses else "1=1"


class TransactionService:

    def __init__(self) -> None:
        self.db = get_lakehouse()
        self.table = "curated.fin_transactions"

    async def list_transactions(
        self, filters: TransactionFilterParams
    ) -> PaginatedResponse[TransactionResponse]:
        where = _build_where(filters)
        offset = (filters.page - 1) * filters.page_size
        cache_key = f"txn:list:{hash(where)}:{filters.page}:{filters.page_size}"

        cached = cache_get(cache_key)
        if cached:
            return PaginatedResponse[TransactionResponse](**cached)

        total = self.db.count(self.table, where)
        sql = f"""
            SELECT *
            FROM {self.table}
            WHERE {where}
            ORDER BY transaction_datetime DESC
            LIMIT {filters.page_size} OFFSET {offset}
        """
        df = self.db.query(sql)
        df = transform_transactions(df)

        records = [TransactionResponse(**row) for row in df.to_dict("records")]
        meta = Meta(
            page=filters.page,
            page_size=filters.page_size,
            total_records=total,
            total_pages=math.ceil(total / filters.page_size),
        )
        response = PaginatedResponse[TransactionResponse](data=records, meta=meta)
        cache_set(cache_key, response.model_dump(), ttl=settings.cache_ttl_seconds)
        return response

    async def get_transaction(self, transaction_id: str) -> SingleResponse[TransactionResponse]:
        cache_key = f"txn:single:{transaction_id}"
        cached = cache_get(cache_key)
        if cached:
            return SingleResponse[TransactionResponse](**cached)

        sql = f"SELECT * FROM {self.table} WHERE transaction_id = '{transaction_id}' LIMIT 1"
        df = self.db.query(sql)
        if df.empty:
            return None
        df = transform_transactions(df)
        record = TransactionResponse(**df.to_dict("records")[0])
        response = SingleResponse[TransactionResponse](data=record)
        cache_set(cache_key, response.model_dump(), ttl=settings.cache_ttl_seconds)
        return response

    async def batch_lookup(
        self, request: TransactionBatchRequest
    ) -> TransactionBatchResponse:
        ids_str = ",".join(f"'{tid}'" for tid in request.transaction_ids)
        sql = f"SELECT * FROM {self.table} WHERE transaction_id IN ({ids_str})"
        df = self.db.query(sql)
        df = transform_transactions(df)
        found_ids = set(df["transaction_id"].tolist()) if not df.empty else set()
        not_found = [tid for tid in request.transaction_ids if tid not in found_ids]
        found = [TransactionResponse(**row) for row in df.to_dict("records")]
        return TransactionBatchResponse(found=found, not_found=not_found)

    async def get_daily_summary(
        self, process_date: Optional[str] = None
    ) -> list[DailySummaryResponse]:
        date_filter = f"AND process_date = DATE '{process_date}'" if process_date else ""
        cache_key = f"txn:summary:{process_date or 'latest'}"
        cached = cache_get(cache_key)
        if cached:
            return [DailySummaryResponse(**r) for r in cached]

        sql = f"""
            SELECT
                process_date     AS summary_date,
                branch_id,
                transaction_type,
                currency_code,
                txn_count,
                total_amount_usd,
                avg_amount_usd,
                max_amount_usd,
                high_value_count,
                ctr_eligible_count
            FROM analytics.fin_daily_txn_summary
            WHERE 1=1 {date_filter}
            ORDER BY summary_date DESC, branch_id, transaction_type
            LIMIT 5000
        """
        df = self.db.query(sql)
        records = [DailySummaryResponse(**row) for row in df.to_dict("records")]
        cache_set(cache_key, [r.model_dump() for r in records], ttl=settings.cache_ttl_seconds)
        return records
