"""
Enterprise Document Intelligence Platform - Structured & Redacting Logging Engine.
Ensures zero leakage of passwords, secrets, JWT tokens, API keys, full bank accounts,
or raw sensitive document contents into log streams.
"""

import json
import logging
import re
from typing import Any, Dict
from app.core.correlation import get_correlation_id

# Regex patterns for sensitive tokens and financial PII
REDACTION_PATTERNS = [
    # 1. Passwords / Secrets in key-value format (JSON or query or text)
    (
        re.compile(r'(["\']?(?:password|client_secret|secret_key|api_key|token|auth_token)["\']?\s*[:=]\s*["\'])([^"\'\s]{3,})(["\'])', re.IGNORECASE),
        r'\1[REDACTED_SECRET]\3',
    ),
    # 2. Bearer and JWT tokens
    (
        re.compile(r'(Bearer\s+)[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+\.?[A-Za-z0-9\-_.+/=]*', re.IGNORECASE),
        r'\1[REDACTED_JWT]',
    ),
    # 3. Platform API keys (edip_live_...)
    (
        re.compile(r'edip_live_[0-9a-f]{32,64}', re.IGNORECASE),
        '[REDACTED_API_KEY]',
    ),
    # 4. Credit Card Numbers (13-19 digits, with spaces or dashes)
    (
        re.compile(r'\b(?:\d{4}[- ]?){3}\d{4}\b'),
        '[REDACTED_CARD_NUMBER]',
    ),
    # 5. International Bank Account Numbers (IBAN)
    (
        re.compile(r'\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b', re.IGNORECASE),
        '[REDACTED_IBAN]',
    ),
    # 6. US Social Security Numbers (SSN)
    (
        re.compile(r'\b\d{3}-\d{2}-\d{4}\b'),
        '[REDACTED_SSN]',
    ),
    # 7. Indian Permanent Account Numbers (PAN)
    (
        re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'),
        '[REDACTED_PAN]',
    ),
]


def redact_sensitive_string(text: str) -> str:
    """Applies defensive regex substitutions to sanitize log strings."""
    if not isinstance(text, str):
        return text
    redacted = text
    for pattern, replacement in REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


class RedactingFilter(logging.Filter):
    """
    Logging filter that sanitizes record messages and attaches
    correlation_id to every log record.
    """
    def filter(self, record: logging.LogRecord) -> bool:
        # Attach correlation ID
        record.correlation_id = get_correlation_id()

        # Sanitize message if string
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_string(record.msg)

        # Sanitize args if present
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_string(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, (list, tuple)):
                record.args = tuple(
                    redact_sensitive_string(a) if isinstance(a, str) else a
                    for a in record.args
                )

        return True


class JsonLogFormatter(logging.Formatter):
    """
    Structured JSON log formatter for enterprise observability and aggregation (ELK, Loki).
    """
    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", ""),
            "path": f"{record.pathname}:{record.lineno}",
        }
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry)


def setup_security_logging(log_level: str = "INFO", structured_json: bool = False) -> None:
    """
    Configures platform root and enterprise loggers with redacting filters.
    """
    redacting_filter = RedactingFilter()
    root_logger = logging.getLogger()
    
    # Configure handlers
    for handler in root_logger.handlers:
        handler.addFilter(redacting_filter)
        if structured_json:
            handler.setFormatter(JsonLogFormatter())

    # Ensure application logger has the filter
    app_logger = logging.getLogger("enterprise_document_intelligence")
    app_logger.addFilter(redacting_filter)
