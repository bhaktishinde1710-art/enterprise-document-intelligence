from abc import ABC, abstractmethod
from typing import List, Optional
from app.services.ocr.models import OCRDocumentResult, OCRTextElement
from app.services.layout.models import DocumentLayoutResult, PageLayout


class BaseLayoutAnalyzer(ABC):
    """
    Abstract Base Class for Document Layout Analyzers.
    Defines the contract for spatial bounding box analysis, reading order reconstruction,
    table detection, key-value association, and structural zoning.
    """

    @abstractmethod
    def analyze_page(
        self,
        page_elements: List[OCRTextElement],
        page_width: int,
        page_height: int,
        page_number: int,
        doc_type: Optional[str] = None,
    ) -> PageLayout:
        """
        Analyzes spatial layout for a single page of text elements.
        """
        pass

    @abstractmethod
    def analyze_document(
        self,
        ocr_result: OCRDocumentResult,
        doc_type: Optional[str] = None,
    ) -> DocumentLayoutResult:
        """
        Processes entire OCR extraction document result into a structured layout representation.
        """
        pass

    @abstractmethod
    def get_approach_name(self) -> str:
        """Returns the identifier of the layout approach (e.g. spatial_geometric_heuristics)."""
        pass

    @abstractmethod
    def get_approach_version(self) -> str:
        """Returns the version string of the analyzer."""
        pass
