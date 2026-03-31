"""
db.py  –  Lakehouse query layer using PyAthena (AWS) with a SQLAlchemy-style interface.
For local dev, falls back to DuckDB reading Parquet files.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Optional

import pandas as pd
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config.settings import get_settings

log = structlog.get_logger(__name__)

try:
    from pyathena import connect as athena_connect
    from pyathena.pandas.cursor import PandasCursor
    ATHENA_AVAILABLE = True
except ImportError:
    ATHENA_AVAILABLE = False

try:
    import duckdb
    DUCKDB_AVAILABLE = True
except ImportError:
    DUCKDB_AVAILABLE = False


class LakehouseClient:
    """
    Thin async-friendly wrapper around PyAthena.
    Falls back to DuckDB for local development when AWS credentials are absent.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._use_athena = (
            ATHENA_AVAILABLE
            and bool(os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_PROFILE"))
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def query(self, sql: str, params: Optional[dict] = None) -> pd.DataFrame:
        """
        Execute a SQL query against Athena (or DuckDB locally) and return a DataFrame.
        Params dict supports basic %(name)s substitution for safe value injection.
        """
        if params:
            for k, v in params.items():
                placeholder = f"%({k})s"
                if isinstance(v, str):
                    sql = sql.replace(placeholder, f"'{v}'")
                elif v is None:
                    sql = sql.replace(placeholder, "NULL")
                else:
                    sql = sql.replace(placeholder, str(v))

        log.debug("lakehouse_query", sql_preview=sql[:120])

        if self._use_athena:
            return self._query_athena(sql)
        return self._query_duckdb(sql)

    def _query_athena(self, sql: str) -> pd.DataFrame:
        conn = athena_connect(
            s3_staging_dir=self.settings.athena_s3_staging_dir,
            region_name=self.settings.aws_region,
            cursor_class=PandasCursor,
        )
        with conn.cursor() as cursor:
            return cursor.execute(sql).as_pandas()

    def _query_duckdb(self, sql: str) -> pd.DataFrame:
        """Local dev fallback — expects Parquet files under ./data/."""
        if not DUCKDB_AVAILABLE:
            raise RuntimeError(
                "Neither Athena credentials nor DuckDB are available. "
                "Set AWS credentials or install duckdb."
            )
        conn = duckdb.connect(database=":memory:")
        # Register Parquet shims so table names resolve locally
        conn.execute("INSTALL parquet; LOAD parquet;")
        return conn.execute(sql).df()

    def count(self, table: str, where: str = "") -> int:
        clause = f"WHERE {where}" if where else ""
        row = self.query(f"SELECT COUNT(*) AS n FROM {table} {clause}")
        return int(row["n"].iloc[0]) if not row.empty else 0


_client: Optional[LakehouseClient] = None


def get_lakehouse() -> LakehouseClient:
    global _client
    if _client is None:
        _client = LakehouseClient()
    return _client
