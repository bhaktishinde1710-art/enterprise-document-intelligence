import hashlib
import json
from datetime import datetime, timedelta
from typing import Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.integration import IdempotencyRecord
import logging

logger = logging.getLogger(__name__)


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused with a different request payload."""
    pass


class IdempotencyService:
    """
    Ensures safe retryability for mutation endpoints by recording request hashes
    and serving cached responses on duplicate requests.
    """

    @staticmethod
    def compute_hash(payload: Any) -> str:
        """Computes deterministic SHA-256 hash of payload."""
        if isinstance(payload, bytes):
            raw_bytes = payload
        elif isinstance(payload, str):
            raw_bytes = payload.encode("utf-8")
        elif isinstance(payload, dict) or isinstance(payload, list):
            raw_bytes = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        elif payload is None:
            raw_bytes = b""
        else:
            raw_bytes = str(payload).encode("utf-8")

        return hashlib.sha256(raw_bytes).hexdigest()

    @staticmethod
    def check_idempotency(
        db: Session,
        key: str,
        tenant_id: str,
        path: str,
        method: str,
        payload: Any,
    ) -> Optional[Tuple[int, Optional[Dict[str, Any]], str]]:
        """
        Inspects whether this key was previously used.
        Returns cached (status_code, headers, body) if identical,
        raises IdempotencyConflictError if payload mismatch,
        or None if no active record exists.
        """
        if not key:
            return None

        current_hash = IdempotencyService.compute_hash(payload)
        now = datetime.utcnow()

        record = db.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.idempotency_key == key,
                IdempotencyRecord.tenant_id == tenant_id,
            )
        ).scalars().first()

        if not record:
            return None

        # Check expiration
        if record.expires_at <= now:
            logger.info(f"Idempotency record for key '{key}' has expired. Purging.")
            db.delete(record)
            db.commit()
            return None

        # Check payload consistency
        if record.request_payload_hash != current_hash:
            raise IdempotencyConflictError(
                f"Idempotency key '{key}' was previously used with a different request payload or method."
            )

        logger.info(f"Idempotency cache hit for key '{key}'. Replaying status {record.response_status_code}.")
        return (
            record.response_status_code,
            record.response_headers,
            record.response_body or "",
        )

    @staticmethod
    def record_response(
        db: Session,
        key: str,
        tenant_id: str,
        path: str,
        method: str,
        payload: Any,
        status_code: int,
        headers: Optional[Dict[str, Any]] = None,
        body: str = "",
        ttl_hours: int = 24,
    ) -> IdempotencyRecord:
        """
        Stores response in the idempotency registry for future safe retries.
        """
        if not key:
            return None

        payload_hash = IdempotencyService.compute_hash(payload)
        now = datetime.utcnow()
        expires_at = now + timedelta(hours=ttl_hours)

        # Check existing
        existing = db.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.idempotency_key == key,
                IdempotencyRecord.tenant_id == tenant_id,
            )
        ).scalars().first()

        if existing:
            existing.request_payload_hash = payload_hash
            existing.response_status_code = status_code
            existing.response_headers = headers
            existing.response_body = body
            existing.expires_at = expires_at
            db.commit()
            return existing

        new_record = IdempotencyRecord(
            idempotency_key=key,
            tenant_id=tenant_id,
            request_path=path[:255],
            request_method=method[:10].upper(),
            request_payload_hash=payload_hash,
            response_status_code=status_code,
            response_headers=headers,
            response_body=body,
            created_at=now,
            expires_at=expires_at,
        )
        db.add(new_record)
        db.commit()
        db.refresh(new_record)
        return new_record
