"""
routers/stream.py  –  Server-Sent Events (SSE) streaming endpoints.

Downstream consumers can connect to these endpoints to receive
real-time pushes of new transactions and AML alerts without polling.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import AsyncGenerator

import structlog
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from src.services.transaction_service import TransactionService
from src.services.risk_service import RiskService
from src.utils.auth import get_current_caller

router = APIRouter()
log = structlog.get_logger(__name__)

_HEARTBEAT_INTERVAL = 15   # seconds


async def _sse_line(data: dict) -> str:
    """Format a dict as an SSE data line."""
    return f"data: {json.dumps(data, default=str)}\n\n"


async def _heartbeat_line() -> str:
    return f": heartbeat {datetime.now(timezone.utc).isoformat()}\n\n"


async def _transaction_generator(
    service: TransactionService,
    poll_interval: int,
) -> AsyncGenerator[str, None]:
    """
    Polls the latest transactions every `poll_interval` seconds and
    yields new records as SSE events. In production, replace with a
    Kafka / Kinesis consumer for true push semantics.
    """
    from src.models.request_models import TransactionFilterParams
    from datetime import date, timedelta

    last_seen_id: str | None = None
    today = date.today().isoformat()

    while True:
        try:
            filters = TransactionFilterParams(
                start_date=today, page=1, page_size=50, status="SETTLED"
            )
            result = await service.list_transactions(filters)
            for txn in result.data:
                if last_seen_id and txn.transaction_id == last_seen_id:
                    break
                yield await _sse_line({"event": "transaction", "payload": txn.model_dump()})
            if result.data:
                last_seen_id = result.data[0].transaction_id
        except Exception as exc:
            log.error("stream_error", error=str(exc))
            yield await _sse_line({"event": "error", "message": str(exc)})

        # Heartbeat to keep the connection alive
        yield await _heartbeat_line()
        await asyncio.sleep(poll_interval)


async def _alert_generator(service: RiskService) -> AsyncGenerator[str, None]:
    """Streams new HIGH-severity AML alerts as SSE events."""
    from src.models.request_models import AmlAlertFilterParams

    while True:
        try:
            filters = AmlAlertFilterParams(alert_status="OPEN", min_aml_score=70, page=1, page_size=20)
            result = await service.list_aml_alerts(filters)
            for alert in result.data:
                yield await _sse_line({"event": "aml_alert", "payload": alert.model_dump()})
        except Exception as exc:
            yield await _sse_line({"event": "error", "message": str(exc)})
        yield await _heartbeat_line()
        await asyncio.sleep(30)


@router.get("/transactions")
async def stream_transactions(
    poll_interval: int = Query(10, ge=5, le=60, description="Poll interval in seconds"),
    caller: str = Depends(get_current_caller),
):
    """
    SSE stream of settled transactions (today).
    Connect with: `curl -N -H 'X-API-Key: ...' /v1/stream/transactions`
    """
    service = TransactionService()
    return StreamingResponse(
        _transaction_generator(service, poll_interval),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/alerts/aml")
async def stream_aml_alerts(caller: str = Depends(get_current_caller)):
    """SSE stream of new high-severity AML alerts."""
    service = RiskService()
    return StreamingResponse(
        _alert_generator(service),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
