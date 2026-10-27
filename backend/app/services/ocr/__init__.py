from app.services.ocr.models import (
    OCRTextElement,
    OCRPageResult,
    OCRDocumentResult,
)
from app.services.ocr.base import BaseOCREngine
from app.services.ocr.paddleocr_engine import PaddleOCREngine
from app.services.ocr.service import OCRService, get_ocr_service, default_ocr_service

__all__ = [
    "OCRTextElement",
    "OCRPageResult",
    "OCRDocumentResult",
    "BaseOCREngine",
    "PaddleOCREngine",
    "OCRService",
    "get_ocr_service",
    "default_ocr_service",
]
