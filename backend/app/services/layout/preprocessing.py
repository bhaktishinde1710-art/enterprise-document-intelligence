import math
from typing import List, Tuple
from app.services.layout.models import NormalizedBBox


def normalize_bbox(
    bbox: List[float],
    page_width: int,
    page_height: int,
) -> NormalizedBBox:
    """
    Normalizes a pixel bounding box [x1, y1, x2, y2] against page dimensions
    and calculates spatial center, dimensions, and relative page quadrant.
    """
    # Defensive coordinate extraction
    if not bbox or len(bbox) < 4:
        bbox = [0.0, 0.0, 0.0, 0.0]

    raw_x1 = float(bbox[0])
    raw_y1 = float(bbox[1])
    raw_x2 = float(bbox[2])
    raw_y2 = float(bbox[3])

    x1 = max(0.0, min(raw_x1, raw_x2))
    y1 = max(0.0, min(raw_y1, raw_y2))
    x2 = max(x1, max(raw_x1, raw_x2))
    y2 = max(y1, max(raw_y1, raw_y2))

    pw = float(page_width) if page_width and page_width > 0 else max(x2, 1000.0)
    ph = float(page_height) if page_height and page_height > 0 else max(y2, 1000.0)

    nx1 = round(min(1.0, max(0.0, x1 / pw)), 4)
    ny1 = round(min(1.0, max(0.0, y1 / ph)), 4)
    nx2 = round(min(1.0, max(0.0, x2 / pw)), 4)
    ny2 = round(min(1.0, max(0.0, y2 / ph)), 4)

    width = round(x2 - x1, 2)
    height = round(y2 - y1, 2)
    center_x = round((x1 + x2) / 2.0, 2)
    center_y = round((y1 + y2) / 2.0, 2)

    # 3x3 Relative page quadrant
    if ny2 <= 0.33:
        v_pos = "top"
    elif ny1 >= 0.67:
        v_pos = "bottom"
    else:
        v_pos = "middle"

    if nx2 <= 0.33:
        h_pos = "left"
    elif nx1 >= 0.67:
        h_pos = "right"
    else:
        h_pos = "center"

    page_position = f"{v_pos}-{h_pos}"

    return NormalizedBBox(
        x1=round(x1, 2),
        y1=round(y1, 2),
        x2=round(x2, 2),
        y2=round(y2, 2),
        nx1=nx1,
        ny1=ny1,
        nx2=nx2,
        ny2=ny2,
        width=width,
        height=height,
        center_x=center_x,
        center_y=center_y,
        page_position=page_position,
    )


def horizontal_overlap(box_a: List[float], box_b: List[float]) -> float:
    """Calculates horizontal pixel overlap between two bounding boxes."""
    return max(0.0, min(box_a[2], box_b[2]) - max(box_a[0], box_b[0]))


def vertical_overlap(box_a: List[float], box_b: List[float]) -> float:
    """Calculates vertical pixel overlap between two bounding boxes."""
    return max(0.0, min(box_a[3], box_b[3]) - max(box_a[1], box_b[1]))


def iou(box_a: List[float], box_b: List[float]) -> float:
    """Calculates Intersection over Union (IoU) of two bounding boxes."""
    inter_w = horizontal_overlap(box_a, box_b)
    inter_h = vertical_overlap(box_a, box_b)
    inter_area = inter_w * inter_h
    if inter_area <= 0:
        return 0.0

    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union_area = area_a + area_b - inter_area
    if union_area <= 0:
        return 0.0
    return round(inter_area / union_area, 4)


def merge_bboxes(bboxes: List[List[float]]) -> List[float]:
    """Merges a list of bounding boxes into their enclosing minimum bounding rectangle."""
    if not bboxes:
        return [0.0, 0.0, 0.0, 0.0]
    min_x = min(b[0] for b in bboxes)
    min_y = min(b[1] for b in bboxes)
    max_x = max(b[2] for b in bboxes)
    max_y = max(b[3] for b in bboxes)
    return [round(min_x, 2), round(min_y, 2), round(max_x, 2), round(max_y, 2)]


def euclidean_distance(pt_a: Tuple[float, float], pt_b: Tuple[float, float]) -> float:
    """Calculates Euclidean pixel distance between two 2D points."""
    return round(math.sqrt((pt_a[0] - pt_b[0]) ** 2 + (pt_a[1] - pt_b[1]) ** 2), 2)
