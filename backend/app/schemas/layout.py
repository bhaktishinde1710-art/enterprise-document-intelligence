from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class NormalizedBBoxSchema(BaseModel):
    """Normalized spatial coordinates with relative metrics."""
    x1: float = Field(..., description="Top-left X coordinate in pixels")
    y1: float = Field(..., description="Top-left Y coordinate in pixels")
    x2: float = Field(..., description="Bottom-right X coordinate in pixels")
    y2: float = Field(..., description="Bottom-right Y coordinate in pixels")
    nx1: float = Field(..., ge=0.0, le=1.0, description="Normalized top-left X [0.0, 1.0]")
    ny1: float = Field(..., ge=0.0, le=1.0, description="Normalized top-left Y [0.0, 1.0]")
    nx2: float = Field(..., ge=0.0, le=1.0, description="Normalized bottom-right X [0.0, 1.0]")
    ny2: float = Field(..., ge=0.0, le=1.0, description="Normalized bottom-right Y [0.0, 1.0]")
    width: float = Field(..., description="Bounding box pixel width")
    height: float = Field(..., description="Bounding box pixel height")
    center_x: float = Field(..., description="Center horizontal point in pixels")
    center_y: float = Field(..., description="Center vertical point in pixels")
    page_position: str = Field(..., description="Relative 3x3 quadrant on page (e.g. top-left, middle-center)")


class LayoutElementResponse(BaseModel):
    """Individual layout text block or structured unit with reading order and classification."""
    id: str = Field(..., description="Unique element identifier")
    page_number: int = Field(..., ge=1, description="1-indexed page number")
    element_type: str = Field(..., description="Layout element type (HEADING, PARAGRAPH, HEADER, FOOTER, etc.)")
    detection_type: str = Field(default="DETECTED", description="DETECTED (direct OCR) or INFERRED (heuristic/structural)")
    text: str = Field(..., description="Text content")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score")
    bbox: List[float] = Field(..., description="Absolute pixel bounding box [x1, y1, x2, y2]")
    normalized_bbox: NormalizedBBoxSchema = Field(..., description="Normalized coordinates [0, 1]")
    reading_order: int = Field(..., ge=0, description="Reconstructed logical reading order index")
    parent_id: Optional[str] = Field(default=None, description="Parent layout block identifier if nested")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional structural attributes")


class TableCellResponse(BaseModel):
    """A cell within a detected table region."""
    row_index: int = Field(..., ge=0, description="0-indexed row position")
    col_index: int = Field(..., ge=0, description="0-indexed column position")
    text: str = Field(..., description="Cell text content")
    bbox: List[float] = Field(..., description="Cell bounding box [x1, y1, x2, y2]")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Cell OCR confidence")


class TableRowResponse(BaseModel):
    """A single row containing cells in a table."""
    row_index: int = Field(..., ge=0, description="0-indexed row position")
    cells: List[TableCellResponse] = Field(default_factory=list, description="Row cells")
    bbox: List[float] = Field(..., description="Row bounding box [x1, y1, x2, y2]")


class TableRegionResponse(BaseModel):
    """Detected tabular region with rows, columns, and headers."""
    id: str = Field(..., description="Table identifier")
    page_number: int = Field(..., ge=1, description="1-indexed page number")
    bbox: List[float] = Field(..., description="Table boundary [x1, y1, x2, y2]")
    normalized_bbox: NormalizedBBoxSchema = Field(..., description="Normalized boundary")
    rows_count: int = Field(..., ge=1, description="Total number of detected rows")
    cols_count: int = Field(..., ge=1, description="Total number of detected columns")
    headers: List[str] = Field(default_factory=list, description="Extracted table header column names")
    rows: List[TableRowResponse] = Field(default_factory=list, description="Structured table rows")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Aggregate table detection confidence")
    detection_type: str = Field(default="INFERRED", description="Spatial-heuristic inference")


class KeyValuePairResponse(BaseModel):
    """Detected key-value spatial association."""
    id: str = Field(..., description="Key-value pair identifier")
    page_number: int = Field(..., ge=1, description="1-indexed page number")
    key_text: str = Field(..., description="Label or field name")
    value_text: str = Field(..., description="Associated value content")
    key_bbox: List[float] = Field(..., description="Label bounding box [x1, y1, x2, y2]")
    value_bbox: List[float] = Field(..., description="Value bounding box [x1, y1, x2, y2]")
    combined_bbox: List[float] = Field(..., description="Enclosing bounding box [x1, y1, x2, y2]")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Combined confidence score")
    direction: str = Field(..., description="Spatial relationship: HORIZONTAL, VERTICAL, or INLINE")
    detection_type: str = Field(default="INFERRED", description="Spatial proximity inference")


class DocumentZoningResponse(BaseModel):
    """Document-specific layout zoning and structural partitioning."""
    document_type: str = Field(..., description="INVOICE, CONTRACT, FORM, or UNKNOWN")
    zones: Dict[str, List[str]] = Field(default_factory=dict, description="Zone name to element IDs mapping")
    description: str = Field(..., description="Zoning description and functional mapping")


class PageLayoutResponse(BaseModel):
    """Layout analysis output for an individual page."""
    page_number: int = Field(..., ge=1, description="1-indexed page number")
    width: int = Field(..., ge=0, description="Page width in pixels")
    height: int = Field(..., ge=0, description="Page height in pixels")
    elements: List[LayoutElementResponse] = Field(default_factory=list, description="All classified layout elements")
    reading_order_elements: List[LayoutElementResponse] = Field(
        default_factory=list, description="Elements sorted in reconstructed reading order"
    )
    tables: List[TableRegionResponse] = Field(default_factory=list, description="Detected table regions")
    key_values: List[KeyValuePairResponse] = Field(default_factory=list, description="Detected key-value pairs")
    zoning: Optional[DocumentZoningResponse] = Field(default=None, description="Document-type specific layout zoning")


class DocumentLayoutResponse(BaseModel):
    """Comprehensive document-level layout analysis result."""
    document_id: str = Field(..., description="Document identifier")
    status: str = Field(..., description="LAYOUT_COMPLETED, LAYOUT_FAILED")
    page_count: int = Field(default=1, ge=1, description="Total document pages")
    total_elements: int = Field(default=0, ge=0, description="Total detected layout elements")
    total_tables: int = Field(default=0, ge=0, description="Total detected table regions")
    total_key_values: int = Field(default=0, ge=0, description="Total detected key-value associations")
    reading_order_strategy: str = Field(
        default="top_to_bottom_multi_column", description="Algorithm used for reading order reconstruction"
    )
    layout_approach: str = Field(
        default="spatial_geometric_heuristics", description="Layout analysis methodology"
    )
    processing_time_ms: float = Field(default=0.0, ge=0.0, description="Layout analysis latency in milliseconds")
    pages: List[PageLayoutResponse] = Field(default_factory=list, description="Page-by-page layout details")
    summary: Dict[str, Any] = Field(default_factory=dict, description="Structural and semantic summary")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), description="Timestamp of layout analysis"
    )
