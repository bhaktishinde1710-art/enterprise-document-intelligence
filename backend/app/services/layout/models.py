import enum
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ElementType(str, enum.Enum):
    HEADING = "HEADING"
    PARAGRAPH = "PARAGRAPH"
    TEXT_BLOCK = "TEXT_BLOCK"
    HEADER = "HEADER"
    FOOTER = "FOOTER"
    LIST_ITEM = "LIST_ITEM"
    TABLE = "TABLE"
    TABLE_ROW = "TABLE_ROW"
    TABLE_CELL = "TABLE_CELL"
    KEY_VALUE = "KEY_VALUE"
    KEY_LABEL = "KEY_LABEL"
    KEY_VALUE_PAIR = "KEY_VALUE_PAIR"
    SIGNATURE_BLOCK = "SIGNATURE_BLOCK"
    METADATA_BLOCK = "METADATA_BLOCK"


class DetectionType(str, enum.Enum):
    DETECTED = "DETECTED"
    INFERRED = "INFERRED"


class NormalizedBBox(BaseModel):
    """Normalized spatial coordinates with relative metrics."""
    x1: float
    y1: float
    x2: float
    y2: float
    nx1: float  # [0.0, 1.0]
    ny1: float  # [0.0, 1.0]
    nx2: float  # [0.0, 1.0]
    ny2: float  # [0.0, 1.0]
    width: float
    height: float
    center_x: float
    center_y: float
    page_position: str  # e.g., "top-left", "middle-center", "bottom-right"


class LayoutElement(BaseModel):
    """Individual layout text block or structured unit with reading order and classification."""
    id: str
    page_number: int
    element_type: str
    detection_type: str = DetectionType.DETECTED.value
    text: str
    confidence: float
    bbox: List[float]  # [x1, y1, x2, y2]
    normalized_bbox: NormalizedBBox
    reading_order: int
    parent_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TableCell(BaseModel):
    """A cell within a detected table region."""
    row_index: int
    col_index: int
    text: str
    bbox: List[float]
    confidence: float


class TableRow(BaseModel):
    """A single row containing cells in a table."""
    row_index: int
    cells: List[TableCell] = Field(default_factory=list)
    bbox: List[float]


class TableRegion(BaseModel):
    """Detected tabular region with rows, columns, and headers."""
    id: str
    page_number: int
    bbox: List[float]
    normalized_bbox: NormalizedBBox
    rows_count: int
    cols_count: int
    headers: List[str] = Field(default_factory=list)
    rows: List[TableRow] = Field(default_factory=list)
    confidence: float
    detection_type: str = DetectionType.INFERRED.value


class KeyValuePair(BaseModel):
    """Detected key-value spatial association."""
    id: str
    page_number: int
    key_text: str
    value_text: str
    key_bbox: List[float]
    value_bbox: List[float]
    combined_bbox: List[float]
    confidence: float
    direction: str  # HORIZONTAL, VERTICAL, or INLINE
    detection_type: str = DetectionType.INFERRED.value


class DocumentZoning(BaseModel):
    """Document-specific layout zoning and structural partitioning."""
    document_type: str  # INVOICE, CONTRACT, FORM, or UNKNOWN
    zones: Dict[str, List[str]] = Field(default_factory=dict)
    description: str


class PageLayout(BaseModel):
    """Layout analysis output for an individual page."""
    page_number: int
    width: int
    height: int
    elements: List[LayoutElement] = Field(default_factory=list)
    reading_order_elements: List[LayoutElement] = Field(default_factory=list)
    tables: List[TableRegion] = Field(default_factory=list)
    key_values: List[KeyValuePair] = Field(default_factory=list)
    zoning: Optional[DocumentZoning] = None


class DocumentLayoutResult(BaseModel):
    """Comprehensive document-level layout analysis result."""
    document_id: str
    status: str
    page_count: int = 1
    total_elements: int = 0
    total_tables: int = 0
    total_key_values: int = 0
    reading_order_strategy: str = "top_to_bottom_multi_column"
    layout_approach: str = "spatial_geometric_heuristics"
    processing_time_ms: float = 0.0
    pages: List[PageLayout] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
