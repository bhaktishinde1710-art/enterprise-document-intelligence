from abc import ABC, abstractmethod
from PIL import Image
from app.services.ocr.models import OCRPageResult


class BaseOCREngine(ABC):
    """Abstract Base Class defining the interface for all OCR engine adapters."""

    @abstractmethod
    def process_image(self, image: Image.Image, page_num: int = 1) -> OCRPageResult:
        """
        Processes a single document page as a PIL Image.
        Returns a structured OCRPageResult containing text, confidence, and bounding boxes.
        """
        pass

    @abstractmethod
    def get_engine_name(self) -> str:
        """Returns the human-readable identifier of the OCR engine."""
        pass

    @abstractmethod
    def get_engine_version(self) -> str:
        """Returns the release version of the OCR engine."""
        pass
