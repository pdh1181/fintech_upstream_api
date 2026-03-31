"""
customer_service.py  –  Business logic for customer endpoints.
"""
from __future__ import annotations
import math
import structlog
from src.models.response_models import CustomerBehaviourResponse, CustomerProfileResponse, Meta, PaginatedResponse, SingleResponse
from src.transformers.customer_transformer import transform_customer_profile
from src.utils.cache import cache_get, cache_set
from src.utils.db import get_lakehouse
from src.config.settings import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()


class CustomerService:

    def __init__(self) -> None:
        self.db = get_lakehouse()

    async def get_profile(self, customer_token: str) -> SingleResponse[CustomerProfileResponse] | None:
        cache_key = f"cust:profile:{customer_token}"
        cached = cache_get(cache_key)
        if cached:
            return SingleResponse[CustomerProfileResponse](**cached)

        sql = f"""
            SELECT * FROM curated.fin_customer_360
            WHERE customer_token = '{customer_token}'
            LIMIT 1
        """
        df = self.db.query(sql)
        if df.empty:
            return None
        df = transform_customer_profile(df)
        record = CustomerProfileResponse(**df.to_dict("records")[0])
        response = SingleResponse[CustomerProfileResponse](data=record)
        cache_set(cache_key, response.model_dump(), ttl=settings.cache_ttl_seconds)
        return response

    async def get_behaviour(self, customer_token: str) -> SingleResponse[CustomerBehaviourResponse] | None:
        sql = f"""
            SELECT
                customer_token,
                365 AS period_days,
                txn_count_12m AS txn_count,
                txn_volume_usd_12m AS txn_volume_usd,
                avg_txn_usd_12m AS avg_txn_usd,
                max_txn_usd_12m AS max_txn_usd,
                active_days_12m AS active_days,
                cross_border_txn_count_12m AS cross_border_count,
                high_value_txn_count_12m AS high_value_count,
                estimated_annual_revenue_usd
            FROM curated.fin_customer_360
            WHERE customer_token = '{customer_token}'
            LIMIT 1
        """
        df = self.db.query(sql)
        if df.empty:
            return None
        record = CustomerBehaviourResponse(**df.to_dict("records")[0])
        return SingleResponse[CustomerBehaviourResponse](data=record)

    async def list_segment(self, wealth_segment: str, page: int = 1, page_size: int = 50) -> PaginatedResponse[CustomerProfileResponse]:
        offset = (page - 1) * page_size
        total = self.db.count("curated.fin_customer_360", f"wealth_segment = '{wealth_segment}'")
        sql = f"""
            SELECT * FROM curated.fin_customer_360
            WHERE wealth_segment = '{wealth_segment}'
            ORDER BY segment_rank ASC
            LIMIT {page_size} OFFSET {offset}
        """
        df = self.db.query(sql)
        df = transform_customer_profile(df)
        records = [CustomerProfileResponse(**row) for row in df.to_dict("records")]
        meta = Meta(page=page, page_size=page_size, total_records=total, total_pages=math.ceil(total / page_size))
        return PaginatedResponse[CustomerProfileResponse](data=records, meta=meta)
