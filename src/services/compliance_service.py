"""
compliance_service.py  –  Business logic for CTR and SAR endpoints.
"""
from __future__ import annotations
import math
import structlog
from src.models.request_models import ComplianceFilterParams
from src.models.response_models import CtrReportResponse, Meta, PaginatedResponse, SarCandidateResponse
from src.utils.cache import cache_get, cache_set
from src.utils.db import get_lakehouse
from src.config.settings import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()


class ComplianceService:

    def __init__(self) -> None:
        self.db = get_lakehouse()

    async def list_ctr(self, filters: ComplianceFilterParams) -> PaginatedResponse[CtrReportResponse]:
        clauses = ["1=1"]
        if filters.start_date:
            clauses.append(f"report_date >= DATE '{filters.start_date}'")
        if filters.end_date:
            clauses.append(f"report_date <= DATE '{filters.end_date}'")
        if filters.filing_status:
            clauses.append(f"filing_status = '{filters.filing_status.upper()}'")
        if filters.branch_id:
            clauses.append(f"branch_id = '{filters.branch_id}'")
        where = " AND ".join(clauses)
        offset = (filters.page - 1) * filters.page_size
        total = self.db.count("analytics.fin_ctr_report", where)
        sql = f"""
            SELECT *
            FROM analytics.fin_ctr_report
            WHERE {where}
            ORDER BY report_date DESC, total_cash_usd DESC
            LIMIT {filters.page_size} OFFSET {offset}
        """
        df = self.db.query(sql)
        records = [CtrReportResponse(**row) for row in df.to_dict("records")]
        meta = Meta(page=filters.page, page_size=filters.page_size,
                    total_records=total, total_pages=math.ceil(total / filters.page_size))
        return PaginatedResponse[CtrReportResponse](data=records, meta=meta)

    async def list_sar(self, filters: ComplianceFilterParams) -> PaginatedResponse[SarCandidateResponse]:
        clauses = ["1=1"]
        if filters.filing_status:
            clauses.append(f"submission_status = '{filters.filing_status.upper()}'")
        where = " AND ".join(clauses)
        offset = (filters.page - 1) * filters.page_size
        total = self.db.count("analytics.fin_sar_candidates", where)
        sql = f"""
            SELECT *
            FROM analytics.fin_sar_candidates
            WHERE {where}
            ORDER BY sar_priority_score DESC
            LIMIT {filters.page_size} OFFSET {offset}
        """
        df = self.db.query(sql)
        records = [SarCandidateResponse(**row) for row in df.to_dict("records")]
        meta = Meta(page=filters.page, page_size=filters.page_size,
                    total_records=total, total_pages=math.ceil(total / filters.page_size))
        return PaginatedResponse[SarCandidateResponse](data=records, meta=meta)
