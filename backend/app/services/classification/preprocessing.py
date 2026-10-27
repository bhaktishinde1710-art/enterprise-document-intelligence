import re
from typing import Optional


def clean_document_text(text: Optional[str], max_length: int = 50000) -> str:
    """
    Cleans and normalizes raw OCR / document text for classification inference.
    
    Guarantees:
    - Handles None, empty, or non-string inputs returning empty string.
    - Normalizes line breaks and whitespace.
    - Preserves critical financial, legal, and form tokens.
    - Caps text at max_length characters to defend against memory exhaustion.
    """
    if not text or not isinstance(text, str):
        return ""

    # Normalize line endings
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")

    # Replace control characters except standard whitespace
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", cleaned)

    # Normalize unicode non-breaking spaces and tabs
    cleaned = cleaned.replace("\u00a0", " ").replace("\t", " ")

    # Collapse repetitive whitespace
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n\s*\n+", "\n", cleaned)
    cleaned = cleaned.strip()

    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]

    return cleaned
