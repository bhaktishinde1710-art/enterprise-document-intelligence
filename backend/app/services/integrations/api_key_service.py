import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Tuple, Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
from app.models.integration import APIKey
import logging

logger = logging.getLogger(__name__)


class APIKeyService:
    """
    Manages cryptographic creation, hashing, validation, and lifecycle of API Keys
    for enterprise system integrations.
    """

    @staticmethod
    def hash_key(raw_key: str) -> str:
        """Computes SHA-256 hash of API key."""
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @staticmethod
    def create_api_key(
        db: Session,
        name: str,
        tenant_id: str = "default_tenant",
        role: str = "SERVICE",
        scopes: Optional[List[str]] = None,
        expires_in_days: Optional[int] = None,
        created_by_user_id: Optional[int] = None,
    ) -> Tuple[APIKey, str]:
        """
        Generates high-entropy API key.
        Returns the persistent APIKey entity and the raw secret string (only visible once).
        """
        random_suffix = secrets.token_hex(20)
        raw_key = f"edip_live_{random_suffix}"
        key_prefix = raw_key[:14]  # "edip_live_xxxx"
        hashed_key = APIKeyService.hash_key(raw_key)

        expires_at = None
        if expires_in_days:
            expires_at = datetime.utcnow() + timedelta(days=expires_in_days)

        api_key_record = APIKey(
            name=name,
            key_prefix=key_prefix,
            hashed_key=hashed_key,
            tenant_id=tenant_id,
            role=role,
            scopes=scopes or ["document:read", "document:upload", "ap:review"],
            is_active=True,
            expires_at=expires_at,
            created_at=datetime.utcnow(),
            created_by_user_id=created_by_user_id,
        )
        db.add(api_key_record)
        db.commit()
        db.refresh(api_key_record)

        logger.info(f"Generated API key '{name}' (prefix: {key_prefix}) for tenant '{tenant_id}'")
        return api_key_record, raw_key

    @staticmethod
    def verify_api_key(db: Session, raw_key: str) -> Optional[APIKey]:
        """
        Verifies raw API key against stored cryptographic hash.
        Checks active status and expiration. Updates last_used_at.
        """
        if not raw_key or not raw_key.startswith("edip_"):
            return None

        hashed_key = APIKeyService.hash_key(raw_key)
        now = datetime.utcnow()

        record = db.execute(
            select(APIKey).where(
                APIKey.hashed_key == hashed_key,
                APIKey.is_active == True,
            )
        ).scalars().first()

        if not record:
            return None

        if record.expires_at and record.expires_at <= now:
            logger.warning(f"API key with prefix '{record.key_prefix}' has expired.")
            return None

        record.last_used_at = now
        db.commit()
        return record

    @staticmethod
    def list_api_keys(
        db: Session,
        tenant_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> List[APIKey]:
        """Lists API keys for tenant."""
        query = select(APIKey)
        if tenant_id:
            query = query.where(APIKey.tenant_id == tenant_id)
        query = query.order_by(desc(APIKey.created_at)).offset(skip).limit(limit)
        return list(db.execute(query).scalars().all())

    @staticmethod
    def revoke_api_key(db: Session, key_id: int) -> bool:
        """Deactivates an API key."""
        key_record = db.get(APIKey, key_id)
        if not key_record:
            return False
        key_record.is_active = False
        db.commit()
        logger.info(f"Revoked API key ID {key_id} (prefix: {key_record.key_prefix})")
        return True
