import re
from datetime import date, datetime
from typing import Optional, Tuple

CURRENCY_SYMBOL_MAP = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
    "rs": "INR",
    "rs.": "INR",
    "inr": "INR",
    "usd": "USD",
    "eur": "EUR",
    "gbp": "GBP",
    "cad": "CAD",
    "aud": "AUD",
    "jpy": "JPY",
    "cny": "CNY",
    "chf": "CHF",
    "sgd": "SGD",
}


def clean_text(text: Optional[str]) -> str:
    """Strips leading/trailing whitespace and normalizes internal whitespace."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def detect_currency(raw_text: Optional[str]) -> Optional[str]:
    """
    Detects and normalizes currency symbol or ISO code from raw text.
    Returns standardized ISO 3-letter currency code (e.g., 'USD', 'INR', 'EUR', 'GBP').
    """
    if not raw_text:
        return None

    cleaned = raw_text.strip().lower()

    # 1. Direct symbol check
    for sym, code in CURRENCY_SYMBOL_MAP.items():
        if sym in ["$", "€", "£", "₹"]:
            if sym in cleaned:
                return code

    # 2. Word boundary code check
    for word in re.findall(r"\b[a-zA-Z.]{2,4}\b", cleaned):
        if word in CURRENCY_SYMBOL_MAP:
            return CURRENCY_SYMBOL_MAP[word]

    return None


def parse_monetary_amount(raw_text: Optional[str]) -> Optional[float]:
    """
    Parses a string monetary amount into a clean float value.
    Handles commas, currency signs, whitespace, and negative values.
    Examples:
      '$8,030.00' -> 8030.0
      '1,500.50'  -> 1500.5
      '7.300,00'  -> 7300.0 (European style)
      'USD 120'   -> 120.0
    """
    if not raw_text:
        return None

    # Remove currency symbols and word tokens
    cleaned = re.sub(r"[^\d.,\-]", "", raw_text).strip()
    if not cleaned:
        return None

    # Check for European format with dot thousand separator and comma decimal: 1.234,56
    if re.match(r"^\d{1,3}(?:\.\d{3})+,\d{2}$", cleaned):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        # Standard format: remove commas used as thousand separators
        cleaned = cleaned.replace(",", "")

    try:
        val = float(cleaned)
        return round(val, 2)
    except ValueError:
        return None


# Common date formats
DATE_FORMATS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d %Y",
    "%b %d %Y",
    "%Y.%m.%d",
    "%d.%m.%Y",
]


def parse_date_to_iso(raw_text: Optional[str]) -> Optional[Tuple[str, date]]:
    """
    Attempts to parse a raw date string into an ISO 8601 string ('YYYY-MM-DD')
    and a python datetime.date object.
    """
    if not raw_text:
        return None

    cleaned = clean_text(raw_text)

    # Extract date-like substring if surrounded by other characters
    date_regex = re.search(
        r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|"
        r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}|"
        r"\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{4})",
        cleaned,
        re.IGNORECASE,
    )

    candidate = date_regex.group(1) if date_regex else cleaned

    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(candidate, fmt)
            return dt.strftime("%Y-%m-%d"), dt.date()
        except ValueError:
            pass

    return None
