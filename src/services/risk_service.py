"""
risk_service.py  –  Business logic for risk score and AML alert endpoints.
"""
from __future__ import annotations
import math
import structlog
from src.models.request_models import AmlAlertFilterParams, RiskScoreFilterParams
from src.models.response_models import AmlAlertResponse, Meta, PaginatedResponse, RiskScoreResponse, SingleResponse
from src.transformers.risk_transformer import transform_aml_alerts, transform_risk_scores
from src.utils.cache import cache_get, cache_set
from src.utils.db import get_lakehouse
from src.config.settings import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()


class RiskService:

    def __init__(self) -> None:
        self.db = get_lakehouse()

    async def list_risk_scores(self, filters: RiskScoreFilterParams) -> PaginatedResponse[RiskScoreResponse]:
        clauses = ["1=1"]
        if filters.score_type:
            clauses.append(f"score_type = '{filters.score_type.upper()}'")
        if filters.score_date:
            clauses.append(f"score_date = DATE '{filters.score_date}'")
        if filters.min_score is not None:
            clauses.append(f"score_value >= {filters.min_score}")
        where = " AND ".join(clauses)
        offset = (filters.page - 1) * filters.page_size

        total = self.db.count("curated.fin_risk_scores", where)
        sql = f"""
            SELECT r.*, r2.score_value AS prev_score_value
            FROM curated.fin_risk_scores r
            LEFT JOIN curated.fin_risk_scores r2
                ON r.customer_token = r2.customer_token
                AND r.score_type = r2.score_type
                AND r2.score_date = DATE_ADD('day', -1, r.score_date)
            WHERE {where}
            ORDER BY r.score_date DESC, r.score_value DESC
            LIMIT {filters.page_size} OFFSET {offset}
        """
        df = self.db.query(sql)
        df = transform_risk_scores(df)
        records = [RiskScoreResponse(**row) for row in df.to_dict("records")]
        meta = Meta(page=filters.page, page_size=filters.page_size, total_records=total,
                    total_pages=math.ceil(total / filters.page_size))
        return PaginatedResponse[RiskScoreResponse](data=records, meta=meta)

    async def list_aml_alerts(self, filters: AmlAlertFilterParams) -> PaginatedResponse[AmlAlertResponse]:
        clauses = ["1=1"]
        if filters.alert_status:
            clauses.append(f"alert_status = '{filters.alert_status.upper()}'")
        if filters.min_aml_score is not None:
            clauses.append(f"aml_score >= {filters.min_aml_score}")
        if filters.start_date:
            clauses.append(f"DATE(transaction_datetime) >= DATE '{filters.start_date}'")
        if filters.end_date:
            clauses.append(f"DATE(transaction_datetime) <= DATE '{filters.end_date}'")
        if filters.sanctioned_country is not None:
            clauses.append(f"sanctioned_country = {str(filters.sanctioned_country).lower()}")
        if filters.structuring_flag is not None:
            clauses.append(f"structuring_flag = {str(filters.structuring_flag).lower()}")
        where = " AND ".join(clauses)
        offset = (filters.page - 1) * filters.page_size

        total = self.db.count("analytics.fin_aml_alerts", where)
        sql = f"""
            SELECT *, transaction_id AS alert_id
            FROM analytics.fin_aml_alerts
            WHERE {where}
            ORDER BY aml_score DESC, created_at DESC
            LIMIT {filters.page_size} OFFSET {offset}
        """
        df = self.db.query(sql)
        df = transform_aml_alerts(df)
        records = [AmlAlertResponse(**row) for row in df.to_dict("records")]
        meta = Meta(page=filters.page, page_size=filters.page_size, total_records=total,
                    total_pages=math.ceil(total / filters.page_size))
        return PaginatedResponse[AmlAlertResponse](data=records, meta=meta)
