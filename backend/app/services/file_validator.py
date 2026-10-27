import hashlib
import os
import re
from typing import Tuple, Optional
from app.core.config import settings

# Supported MIME types and extensions
SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
MIME_MAP = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

# Magic signatures
MAGIC_SIGNATURES = {
    "pdf": b"%PDF",
    "png": b"\x89PNG\r\n\x1a\n",
    "jpeg": b"\xff\xd8\xff",
}


def sanitize_filename(filename: str) -> str:
    """Removes path separators, null bytes, and unsafe characters from original filename."""
    # Normalize Windows backslashes so posix basename extracts leaf name safely
    normalized = filename.replace("\\", "/")
    base = os.path.basename(normalized)
    # Remove any lingering relative directory traversals and unsafe characters
    base = base.replace("..", "")
    cleaned = re.sub(r'[\x00/\\?%*:|"<>]+', '_', base).strip()
    return cleaned or "unnamed_document"


def validate_file_content(
    content: bytes,
    original_filename: str,
    declared_content_type: Optional[str] = None,
) -> Tuple[bool, Optional[str], Optional[str], str, str]:
    """
    Validates file content for size, extension, MIME type, and magic byte signatures.
    Returns: (is_valid, safe_ext, mime_type, file_hash, error_message)
    """
    # 1. Empty file check
    file_size = len(content)
    if file_size == 0:
        return False, None, None, "", "Uploaded file is empty (0 bytes)."

    # 2. File size limit
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file_size > max_bytes:
        return (
            False,
            None,
            None,
            "",
            f"File size ({file_size / (1024*1024):.2f}MB) exceeds the maximum allowed limit of {settings.MAX_UPLOAD_SIZE_MB}MB.",
        )

    # 3. Extension check
    _, ext = os.path.splitext(original_filename.lower())
    if ext not in SUPPORTED_EXTENSIONS:
        return (
            False,
            None,
            None,
            "",
            f"Unsupported file extension '{ext}'. Please upload PDF, PNG or JPG/JPEG documents.",
        )

    # 4. Magic bytes validation (prevent extension spoofing)
    safe_ext = ext
    mime_type = MIME_MAP[ext]

    if ext == ".pdf":
        if not content.startswith(MAGIC_SIGNATURES["pdf"]):
            return (
                False,
                None,
                None,
                "",
                "Corrupted or invalid PDF file. File header signature mismatch.",
            )
    elif ext == ".png":
        if not content.startswith(MAGIC_SIGNATURES["png"]):
            return (
                False,
                None,
                None,
                "",
                "Corrupted or invalid PNG file. File header signature mismatch.",
            )
    elif ext in [".jpg", ".jpeg"]:
        if not content.startswith(MAGIC_SIGNATURES["jpeg"]):
            return (
                False,
                None,
                None,
                "",
                "Corrupted or invalid JPEG file. File header signature mismatch.",
            )

    # 5. Compute SHA-256 hash
    file_hash = hashlib.sha256(content).hexdigest()

    return True, safe_ext, mime_type, file_hash, ""
