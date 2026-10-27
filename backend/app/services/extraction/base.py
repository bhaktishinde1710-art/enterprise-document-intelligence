from abc import ABC, abstractmethod
from typing import Any, Optional
from app.services.ocr.models import OCRDocumentResult
from app.services.layout.models import DocumentLayoutResult


class BaseExtractor(ABC):
    """
    Abstract base interface for document information extractors.
    Specialized extractors (Invoice, Contract, Form) inherit and implement `extract`.
    """

    @abstractmethod
    def extract(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult] = None,
        **kwargs: Any,
    ) -> Any:
        """
        Executes information extraction given OCR tokens and layout structure.
        """
        pass
