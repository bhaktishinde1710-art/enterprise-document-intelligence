"""
Enterprise Document Intelligence Platform - Correlation & Distributed Tracing.
Propagates a unique X-Correlation-ID across HTTP requests, background tasks,
agent execution loops, and outbound integration dispatches.
"""

from contextvars import ContextVar
import uuid
import logging
from typing import Optional
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

CORRELATION_ID_CTX: ContextVar[str] = ContextVar("correlation_id", default="")

logger = logging.getLogger("enterprise_document_intelligence.correlation")


def get_correlation_id() -> str:
    """Returns the correlation ID for the active request/task context."""
    cid = CORRELATION_ID_CTX.get()
    if not cid:
        cid = f"corr_{uuid.uuid4().hex[:16]}"
        CORRELATION_ID_CTX.set(cid)
    return cid


def set_correlation_id(correlation_id: str) -> None:
    """Explicitly sets the correlation ID in the current execution context."""
    CORRELATION_ID_CTX.set(correlation_id)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """
    FastAPI / Starlette middleware that extracts incoming X-Correlation-ID headers
    or generates a new correlation token, binding it to the request and response.
    """
    async def dispatch(self, request: Request, call_next) -> Response:
        incoming_id = request.headers.get("X-Correlation-ID") or request.headers.get("x-correlation-id")
        if incoming_id and len(incoming_id.strip()) <= 128:
            correlation_id = incoming_id.strip()
        else:
            correlation_id = f"corr_{uuid.uuid4().hex[:16]}"

        token = CORRELATION_ID_CTX.set(correlation_id)
        try:
            response: Response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            CORRELATION_ID_CTX.reset(token)
