from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod


@dataclass
class PIICandidate:
    """Represents a potential PII finding prior to database persistence."""
    pii_type: PIIType
    text: str
    confidence: float
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    page_number: int = 1
    bounding_box: Optional[List[float]] = None  # [x1, y1, x2, y2]
    detection_method: PIIDetectionMethod = PIIDetectionMethod.PATTERN
    field_name: Optional[str] = None
    notes: Optional[str] = None


class BasePIIDetector(ABC):
    """Abstract interface for modular PII detectors."""

    @property
    @abstractmethod
    def pii_type(self) -> PIIType:
        """The category of PII this detector specializes in."""
        pass

    @abstractmethod
    def detect(
        self,
        text: str,
        page_number: int = 1,
        tokens: Optional[List[Dict[str, Any]]] = None,
        extracted_fields: Optional[Dict[str, Any]] = None,
    ) -> List[PIICandidate]:
        """
        Analyzes raw text, spatial OCR tokens, and extracted domain fields
        to discover PII candidates.
        """
        pass
