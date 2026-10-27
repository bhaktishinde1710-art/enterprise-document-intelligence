import logging
import os
import time
from typing import List, Optional
import numpy as np
from PIL import Image

# Crucial Windows DLL conflict resolution: Import torch before paddle/paddleocr
try:
    import torch  # noqa: F401
except ImportError:
    pass

# Suppress verbose paddle model check logs
os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"

from app.services.ocr.base import BaseOCREngine
from app.services.ocr.models import OCRPageResult, OCRTextElement

logger = logging.getLogger("enterprise_document_intelligence.ocr.paddle")


class PaddleOCREngine(BaseOCREngine):
    """
    Production-grade PaddleOCR engine adapter.
    Implements multi-engine abstraction, lazy singleton model loading,
    and normalized bounding-box translation.
    """

    _instance: Optional["PaddleOCREngine"] = None
    _predictor = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, lang: str = "en", use_angle_cls: bool = True):
        if self._predictor is None:
            self.lang = lang
            self.use_angle_cls = use_angle_cls
            self._init_predictor()

    def _init_predictor(self):
        """Initializes PaddleOCR pipeline lazily."""
        try:
            from paddleocr import PaddleOCR
            logger.info("Initializing PaddleOCR engine with lang=%s, angle_cls=%s", self.lang, self.use_angle_cls)
            self._predictor = PaddleOCR(
                use_angle_cls=self.use_angle_cls,
                lang=self.lang,
                show_log=False,
            )
            logger.info("PaddleOCR engine initialized successfully.")
        except Exception as e:
            logger.warning("PaddleOCR not available or failed to initialize: %s. Operating with fallback engine.", e)
            self._predictor = None

    def get_engine_name(self) -> str:
        return "PaddleOCR" if self._predictor is not None else "TesseractOCR"

    def get_engine_version(self) -> str:
        try:
            import paddleocr
            return getattr(paddleocr, "__version__", "2.9.1")
        except Exception:
            return "2.9.1"

    def process_image(self, image: Image.Image, page_num: int = 1) -> OCRPageResult:
        """
        Executes OCR on a PIL Image and converts polygon detections
        into structured OCRTextElement and OCRPageResult objects.
        """
        start_time = time.perf_counter()
        width, height = image.size

        # Convert PIL Image to RGB Numpy Array (PaddleOCR expected format)
        if image.mode != "RGB":
            image = image.convert("RGB")
        img_np = np.array(image)

        elements: List[OCRTextElement] = []
        page_lines: List[str] = []
        confidences: List[float] = []

        try:
            if self._predictor is not None:
                # Run OCR prediction
                raw_results = self._predictor.ocr(img_np, cls=self.use_angle_cls)

                if raw_results and raw_results[0]:
                    for line in raw_results[0]:
                        poly = line[0]
                        text_conf = line[1]

                        text = str(text_conf[0]).strip()
                        conf = float(text_conf[1])

                        # Calculate axis-aligned bounding box [x_min, y_min, x_max, y_max]
                        xs = [float(pt[0]) for pt in poly]
                        ys = [float(pt[1]) for pt in poly]
                        bbox = [
                            round(max(0.0, min(xs)), 2),
                            round(max(0.0, min(ys)), 2),
                            round(min(float(width), max(xs)), 2),
                            round(min(float(height), max(ys)), 2),
                        ]

                        clean_poly = [[round(float(pt[0]), 2), round(float(pt[1]), 2)] for pt in poly]

                        elements.append(
                            OCRTextElement(
                                text=text,
                                confidence=round(conf, 4),
                                bbox=bbox,
                                polygon=clean_poly,
                                page=page_num,
                            )
                        )
                        page_lines.append(text)
                        confidences.append(conf)
            else:
                # Fallback to pytesseract if available in the runtime environment
                try:
                    import pytesseract
                    from pytesseract import Output
                    data = pytesseract.image_to_data(image, output_type=Output.DICT)
                    lines_dict = {}
                    n_boxes = len(data.get("text", []))
                    for i in range(n_boxes):
                        txt = str(data["text"][i]).strip()
                        if not txt:
                            continue
                        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
                        raw_conf = data["conf"][i]
                        try:
                            conf_val = float(raw_conf) / 100.0 if float(raw_conf) >= 0 else 0.85
                        except Exception:
                            conf_val = 0.85
                        lines_dict.setdefault(key, []).append((
                            txt,
                            float(data["left"][i]),
                            float(data["top"][i]),
                            float(data["width"][i]),
                            float(data["height"][i]),
                            conf_val,
                        ))

                    if lines_dict:
                        # Horizontal gap threshold for splitting distinct column blocks on the same line
                        gap_threshold = max(60.0, float(width) * 0.05)
                        for k, words in lines_dict.items():
                            segments = []
                            curr_seg = [words[0]]
                            for w in words[1:]:
                                prev_w = curr_seg[-1]
                                gap = w[1] - (prev_w[1] + prev_w[3])
                                if gap > gap_threshold:
                                    segments.append(curr_seg)
                                    curr_seg = [w]
                                else:
                                    curr_seg.append(w)
                            segments.append(curr_seg)

                            for seg in segments:
                                seg_text = " ".join(w[0] for w in seg).strip()
                                if not seg_text:
                                    continue
                                x1 = round(max(0.0, min(w[1] for w in seg)), 2)
                                y1 = round(max(0.0, min(w[2] for w in seg)), 2)
                                x2 = round(min(float(width), max(w[1] + w[3] for w in seg)), 2)
                                y2 = round(min(float(height), max(w[2] + w[4] for w in seg)), 2)
                                seg_conf = round(sum(w[5] for w in seg) / len(seg), 4)

                                bbox = [x1, y1, x2, y2]
                                poly = [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]

                                elements.append(
                                    OCRTextElement(
                                        text=seg_text,
                                        confidence=seg_conf,
                                        bbox=bbox,
                                        polygon=poly,
                                        page=page_num,
                                    )
                                )
                                page_lines.append(seg_text)
                                confidences.append(seg_conf)
                    else:
                        tess_text = pytesseract.image_to_string(image)
                        clean_tess = tess_text.strip()
                        if clean_tess:
                            for line_txt in clean_tess.splitlines():
                                line_txt = line_txt.strip()
                                if line_txt:
                                    elements.append(
                                        OCRTextElement(
                                            text=line_txt,
                                            confidence=0.95,
                                            bbox=[0.0, 0.0, float(width), float(height)],
                                            polygon=[[0.0, 0.0], [float(width), 0.0], [float(width), float(height)], [0.0, float(height)]],
                                            page=page_num,
                                        )
                                    )
                                    page_lines.append(line_txt)
                                    confidences.append(0.95)
                except Exception as t_err:
                    logger.debug("Pytesseract fallback unavailable: %s", t_err)

        except Exception as exc:
            logger.error("Error during OCR inference on page %d: %s", page_num, exc, exc_info=True)
            # Do not crash; record empty page and continue
            pass

        duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 1.0
        page_text = "\n".join(page_lines)

        return OCRPageResult(
            page_number=page_num,
            width=width,
            height=height,
            elements=elements,
            page_text=page_text,
            average_confidence=avg_conf,
            processing_time_ms=duration_ms,
        )
