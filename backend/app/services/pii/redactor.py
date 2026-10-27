import io
import os
import re
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image, ImageDraw

from app.models.pii import PIIType, PIIDetection, PIIStatus

logger = logging.getLogger("enterprise_document_intelligence.pii.redactor")


def generate_mask_preview(text: str, pii_type: PIIType) -> str:
    """Generates an obfuscated preview string safe for audit logs and reviewer UI."""
    if not text:
        return "[REDACTED]"
    clean = text.strip()

    if pii_type == PIIType.EMAIL:
        if "@" in clean:
            user_part, domain_part = clean.split("@", 1)
            u_len = len(user_part)
            masked_user = user_part[0] + "***" + (user_part[-1] if u_len > 2 else "")
            return f"{masked_user}@{domain_part}"
        return f"{clean[:1]}***@{clean[-4:]}"

    elif pii_type == PIIType.PHONE:
        digits = re.sub(r"\D", "", clean)
        if len(digits) >= 4:
            return f"***-***-{digits[-4:]}"
        return f"***-{clean[-2:]}"

    elif pii_type == PIIType.ID_NUMBER:
        if len(clean) >= 4:
            return f"***-**-{clean[-4:]}"
        return "***"

    elif pii_type == PIIType.FINANCIAL:
        digits = re.sub(r"\D", "", clean)
        if len(digits) >= 4:
            return f"****-****-****-{digits[-4:]}"
        return f"****-{clean[-2:]}"

    elif pii_type == PIIType.NAME:
        parts = clean.split()
        if len(parts) >= 2:
            return f"{parts[0][0]}*** {parts[-1][0]}***"
        return f"{clean[0]}***"

    elif pii_type == PIIType.ADDRESS:
        if len(clean) > 8:
            return f"{clean[:6]}... [REDACTED_ADDRESS]"
        return "[REDACTED_ADDRESS]"

    return f"[{pii_type.value}_REDACTED]"


def merge_overlapping_boxes(boxes: List[List[float]], padding: float = 3.0) -> List[List[float]]:
    """
    Fuses overlapping or adjacent bounding boxes to prevent gaps in visual redaction.
    Each box is [x1, y1, x2, y2].
    """
    if not boxes:
        return []

    # Apply slight padding to each box
    padded = [[b[0] - padding, b[1] - padding, b[2] + padding, b[3] + padding] for b in boxes]

    merged: List[List[float]] = []
    for box in padded:
        merged_with_existing = False
        for i, existing in enumerate(merged):
            # Check overlap
            if not (box[2] < existing[0] or box[0] > existing[2] or box[3] < existing[1] or box[1] > existing[3]):
                # Overlap detected: fuse into union box
                merged[i] = [
                    min(existing[0], box[0]),
                    min(existing[1], box[1]),
                    max(existing[2], box[2]),
                    max(existing[3], box[3]),
                ]
                merged_with_existing = True
                break
        if not merged_with_existing:
            merged.append(box)

    return merged


class PIIRedactor:
    """
    High-fidelity redaction engine that performs:
    1. In-place pixel burning for images and PDFs.
    2. Elimination of underlying extractable text streams.
    3. Text and structured export sanitization.
    4. Bounding box completeness and verification diagnostics.
    """

    @staticmethod
    def sanitize_text(text: str, detections: List[PIIDetection]) -> str:
        """Replaces detected PII occurrences with categorical masks in text."""
        if not text:
            return ""
        sanitized = text
        # Sort detections by text length descending to avoid partial substring collisions
        valid_detections = [
            d for d in detections
            if d.status != PIIStatus.FALSE_POSITIVE and d.original_text
        ]
        sorted_dets = sorted(valid_detections, key=lambda d: len(d.original_text), reverse=True)

        for d in sorted_dets:
            mask = f"[REDACTED_{d.pii_type.value}]"
            # Replace exact occurrences
            sanitized = re.sub(re.escape(d.original_text), mask, sanitized, flags=re.IGNORECASE)

        return sanitized

    @staticmethod
    def redact_visual_artifact(
        original_file_path: Path,
        output_file_path: Path,
        detections: List[PIIDetection],
        file_type: str,
    ) -> Tuple[bool, List[str]]:
        """
        Generates a separate redacted visual output artifact without touching the original document.
        Returns:
            Tuple[is_fully_redacted: bool, warnings: List[str]]
        """
        warnings: List[str] = []
        is_fully_redacted = True

        # Filter active detections
        active_dets = [
            d for d in detections
            if d.status != PIIStatus.FALSE_POSITIVE and d.is_redacted
        ]

        if not active_dets:
            # Nothing to redact: copy original to output location
            output_file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(original_file_path, "rb") as src, open(output_file_path, "wb") as dst:
                dst.write(src.read())
            return True, []

        # Check for detections missing bounding boxes
        unmapped_count = 0
        for d in active_dets:
            if not d.bounding_box:
                unmapped_count += 1
                warnings.append(
                    f"PII item #{d.id} ({d.pii_type.value}: '{generate_mask_preview(d.original_text, d.pii_type)}') "
                    f"lacks spatial bounding box coordinates. Visual redaction is incomplete."
                )

        if unmapped_count > 0:
            is_fully_redacted = False
            logger.warning(
                "%d PII detections could not be mapped to visual bounding boxes for doc at %s",
                unmapped_count,
                original_file_path,
            )

        # Group bounding boxes by page_number
        boxes_by_page: Dict[int, List[List[float]]] = {}
        for d in active_dets:
            if d.bounding_box:
                try:
                    raw_b = json.loads(d.bounding_box) if isinstance(d.bounding_box, str) else d.bounding_box
                    if isinstance(raw_b, list) and len(raw_b) == 4:
                        p_num = d.page_number or 1
                        boxes_by_page.setdefault(p_num, []).append([float(c) for c in raw_b])
                except Exception as e:
                    logger.warning("Invalid bounding box in PII detection #%d: %s", d.id, e)
                    is_fully_redacted = False

        output_file_path.parent.mkdir(parents=True, exist_ok=True)
        is_pdf = file_type == "application/pdf" or str(original_file_path).lower().endswith(".pdf")

        if is_pdf:
            try:
                import pypdfium2 as pdfium
                with open(original_file_path, "rb") as f:
                    pdf_bytes = f.read()

                pdf = pdfium.PdfDocument(pdf_bytes)
                page_count = len(pdf)
                rendered_pages: List[Image.Image] = []

                for page_idx in range(page_count):
                    page_num = page_idx + 1
                    page = pdf[page_idx]
                    # Render at scale 2.0 (same scale as OCR pipeline)
                    pil_img = page.render(scale=2.0).to_pil().convert("RGB")
                    draw = ImageDraw.Draw(pil_img)

                    # Redact bounding boxes for this page
                    page_boxes = boxes_by_page.get(page_num, [])
                    merged_boxes = merge_overlapping_boxes(page_boxes)

                    for box in merged_boxes:
                        # Draw solid black opaque rectangle directly on pixel canvas
                        draw.rectangle(
                            [int(box[0]), int(box[1]), int(box[2]), int(box[3])],
                            fill=(0, 0, 0),
                            outline=(0, 0, 0),
                        )

                    rendered_pages.append(pil_img)

                # Save all pages as a flattened PDF
                if rendered_pages:
                    rendered_pages[0].save(
                        output_file_path,
                        "PDF",
                        save_all=True,
                        append_images=rendered_pages[1:],
                        quality=95,
                    )
                logger.info(
                    "Flattened, redacted PDF created at %s (%d pages)", output_file_path, len(rendered_pages)
                )

            except Exception as e:
                logger.error("Failed to render and redact PDF artifact: %s", e, exc_info=True)
                warnings.append(f"PDF redaction pipeline error: {str(e)}")
                is_fully_redacted = False

        else:
            # Image file (PNG, JPG, TIFF, etc.)
            try:
                img = Image.open(original_file_path).convert("RGB")
                draw = ImageDraw.Draw(img)

                page_boxes = boxes_by_page.get(1, [])
                merged_boxes = merge_overlapping_boxes(page_boxes)

                for box in merged_boxes:
                    draw.rectangle(
                        [int(box[0]), int(box[1]), int(box[2]), int(box[3])],
                        fill=(0, 0, 0),
                        outline=(0, 0, 0),
                    )

                img.save(output_file_path)
                logger.info("Redacted image artifact created at %s", output_file_path)

            except Exception as e:
                logger.error("Failed to redact image artifact: %s", e, exc_info=True)
                warnings.append(f"Image redaction error: {str(e)}")
                is_fully_redacted = False

        return is_fully_redacted, warnings
