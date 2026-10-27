import re
from typing import Optional


def clean_document_text(text: Optional[str], max_length: int = 50000) -> str:
    """
    Cleans and normalizes raw document/OCR text for classification.
    
    Decisions & Guarantees:
    - Handles None, empty, or whitespace-only strings safely returning "".
    - Normalizes unicode whitespace and line endings (\r\n, \r -> \n).
    - Preserves vital enterprise tokens: currency ($ € £ ¥), decimals, dates, 
      hyphens in IDs (INV-2026-X, W-9), percentages, and legal numbering (e.g. 1.1, Section 4).
    - Collapses repetitive whitespace into clean single spaces.
    - Limits text length to `max_length` characters to prevent memory exhaustion
      while retaining ample context for multi-page documents.
    """
    if not text or not isinstance(text, str):
        return ""

    # Normalize line endings
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")

    # Replace control characters except standard whitespace
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", cleaned)

    # Normalize unicode non-breaking spaces and tabs
    cleaned = cleaned.replace("\u00a0", " ").replace("\t", " ")

    # Collapse multiple consecutive whitespaces and newlines
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n\s*\n+", "\n", cleaned)
    cleaned = cleaned.strip()

    # Cap length to prevent unbounded input memory spikes
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]

    return cleaned


def extract_text_features(text: str) -> dict:
    """
    Extracts structural metadata indicators from document text to aid
    classification explanation and downstream multimodal models.
    """
    cleaned = clean_document_text(text)
    if not cleaned:
        return {
            "char_count": 0,
            "word_count": 0,
            "line_count": 0,
            "has_currency": False,
            "has_legal_covenants": False,
            "has_form_checkboxes": False,
        }

    words = cleaned.split()
    lower_text = cleaned.lower()

    return {
        "char_count": len(cleaned),
        "word_count": len(words),
        "line_count": len(cleaned.splitlines()),
        "has_currency": bool(re.search(r"[\$€£¥]|usd|eur|total amount|subtotal", lower_text)),
        "has_legal_covenants": bool(re.search(r"whereas|indemnif|governing law|in witness whereof", lower_text)),
        "has_form_checkboxes": bool(re.search(r"\[[ xX]?\]|signature:|date:|social security", lower_text)),
    }
