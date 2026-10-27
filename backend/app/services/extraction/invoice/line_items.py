import re
from typing import Dict, List, Optional
from app.services.layout.models import DocumentLayoutResult, LayoutElement, PageLayout, TableCell, TableRegion, TableRow
from app.services.extraction.invoice.base import ExtractedLineItem
from app.services.extraction.invoice.preprocessing import clean_text, parse_monetary_amount

DESCRIPTION_KEYWORDS = ["description", "desc", "particulars", "service", "product", "details", "work"]
FALLBACK_DESC_KEYWORDS = ["item"]
QTY_KEYWORDS = ["qty", "quantity", "units", "hrs", "hours", "count", "qnty", "q'ty"]
PRICE_KEYWORDS = ["rate", "price", "unit price", "unit rate", "cost", "unit cost", "fee"]
TAX_KEYWORDS = ["tax", "vat", "gst", "tax rate", "tax %"]
TOTAL_KEYWORDS = ["amount", "total", "line total", "net amount", "ext price", "ext amount"]


class LineItemsExtractor:
    """Extracts structured line items utilizing detected layout tables and spatial fallback."""

    @classmethod
    def extract_line_items(
        cls,
        layout_result: Optional[DocumentLayoutResult],
        elements: List[LayoutElement],
        line_items_zone_ids: List[str],
    ) -> List[ExtractedLineItem]:
        items: List[ExtractedLineItem] = []

        # Strategy 1: Extract from detected TableRegion structures
        if layout_result and layout_result.pages:
            for page in layout_result.pages:
                for table in page.tables:
                    extracted = cls._extract_from_table(table)
                    if extracted:
                        items.extend(extracted)

        if items:
            return items

        # Strategy 2: Fallback line parsing from line_items_zone or middle elements
        return cls._extract_from_text_elements(elements, line_items_zone_ids)

    @classmethod
    def _extract_from_table(cls, table: TableRegion) -> List[ExtractedLineItem]:
        items: List[ExtractedLineItem] = []
        if not table.rows or len(table.rows) == 0:
            return items

        # Map headers to column roles
        header_map: Dict[str, int] = {}
        headers_to_check = table.headers or [c.text for c in table.rows[0].cells]

        # Check if headers_to_check contains actual header keywords
        has_keyword_header = False
        for h_text in headers_to_check:
            h_lower = h_text.lower().strip()
            if any(kw in h_lower for kw in DESCRIPTION_KEYWORDS + QTY_KEYWORDS + PRICE_KEYWORDS + TOTAL_KEYWORDS):
                has_keyword_header = True
                break

        # 1. High priority description match
        for col_idx, h_text in enumerate(headers_to_check):
            h_lower = h_text.lower().strip()
            for kw in DESCRIPTION_KEYWORDS:
                if kw in h_lower and "col_desc" not in header_map:
                    header_map["col_desc"] = col_idx
                    break
            for kw in QTY_KEYWORDS:
                if kw in h_lower and "col_qty" not in header_map:
                    header_map["col_qty"] = col_idx
                    break
            for kw in PRICE_KEYWORDS:
                if kw in h_lower and "col_price" not in header_map:
                    header_map["col_price"] = col_idx
                    break
            for kw in TAX_KEYWORDS:
                if kw in h_lower and "col_tax" not in header_map:
                    header_map["col_tax"] = col_idx
                    break
            for kw in TOTAL_KEYWORDS:
                if kw in h_lower and "col_total" not in header_map:
                    header_map["col_total"] = col_idx
                    break

        # Fallback description if not found
        if "col_desc" not in header_map:
            for col_idx, h_text in enumerate(headers_to_check):
                h_lower = h_text.lower().strip()
                for kw in FALLBACK_DESC_KEYWORDS:
                    if kw in h_lower and col_idx not in header_map.values():
                        header_map["col_desc"] = col_idx
                        break

        # 2. Dynamic column role inference if headers were generic / data rows
        if "col_price" not in header_map or "col_total" not in header_map:
            num_cols = table.cols_count
            cand_rows = [r for r in table.rows if len(r.cells) >= 3]
            best_triplet = None
            for ca in range(num_cols):
                for cb in range(num_cols):
                    if ca == cb:
                        continue
                    for cc in range(num_cols):
                        if cc in (ca, cb):
                            continue
                        matches = 0
                        for row in cand_rows:
                            c_dict = {c.col_index: parse_monetary_amount(c.text) for c in row.cells}
                            va = c_dict.get(ca)
                            vb = c_dict.get(cb)
                            vc = c_dict.get(cc)
                            if va is not None and vb is not None and vc is not None and va > 0 and vb > 0 and vc > 0:
                                if abs(round(va * vb, 2) - vc) <= 0.05:
                                    matches += 1
                        if matches >= 2 or (len(cand_rows) == 1 and matches == 1):
                            best_triplet = (ca, cb, cc)
                            break
                    if best_triplet:
                        break
                if best_triplet:
                    break

            if best_triplet:
                header_map["col_qty"] = best_triplet[0]
                header_map["col_price"] = best_triplet[1]
                header_map["col_total"] = best_triplet[2]
                if "col_desc" not in header_map:
                    for c_idx in range(num_cols):
                        if c_idx not in best_triplet:
                            header_map["col_desc"] = c_idx
                            break

        # Determine start row (skip header row if table headers actually came from a keyword header row)
        start_row_idx = 1 if has_keyword_header and len(table.rows) > 1 else 0

        for r_idx in range(start_row_idx, len(table.rows)):
            row = table.rows[r_idx]
            if not row.cells:
                continue

            cell_texts = {c.col_index: clean_text(c.text) for c in row.cells}
            full_row_str = " ".join(cell_texts.values()).lower()

            # Skip totals rows that might be at the bottom of the table
            if any(term in full_row_str for term in ["subtotal", "sub total", "tax (", "total amount", "grand total", "total payable"]):
                continue

            desc = ""
            qty = 1.0
            unit_price = None
            tax_rate = None
            line_total = None

            # Retrieve mapped fields
            if "col_desc" in header_map and header_map["col_desc"] in cell_texts:
                desc = cell_texts[header_map["col_desc"]]

            if "col_qty" in header_map and header_map["col_qty"] in cell_texts:
                q_val = parse_monetary_amount(cell_texts[header_map["col_qty"]])
                if q_val is not None and q_val > 0:
                    qty = q_val

            if "col_price" in header_map and header_map["col_price"] in cell_texts:
                unit_price = parse_monetary_amount(cell_texts[header_map["col_price"]])

            if "col_tax" in header_map and header_map["col_tax"] in cell_texts:
                tax_rate = parse_monetary_amount(cell_texts[header_map["col_tax"]])

            if "col_total" in header_map and header_map["col_total"] in cell_texts:
                line_total = parse_monetary_amount(cell_texts[header_map["col_total"]])

            # If description was not resolved by header index, use longest text cell
            if not desc:
                non_num_cells = [
                    t for t in cell_texts.values()
                    if parse_monetary_amount(t) is None and len(t) > 2
                ]
                if non_num_cells:
                    desc = max(non_num_cells, key=len)

            # Strip leading item numbering e.g. "01 ", "1. ", "02) "
            if desc:
                desc = re.sub(r"^\d{1,3}[\.\s\-)]+\s*", "", desc).strip()

            # If line_total or unit_price is available, we have a valid line item
            if desc and (line_total is not None or unit_price is not None):
                if line_total is None and unit_price is not None:
                    line_total = round(qty * unit_price, 2)
                elif unit_price is None and line_total is not None and qty > 0:
                    unit_price = round(line_total / qty, 2)

                # Confidence calculation
                conf = 0.85
                if unit_price is not None and line_total is not None:
                    expected = round(qty * unit_price, 2)
                    if abs(expected - line_total) <= 0.05:
                        conf = 0.96

                items.append(
                    ExtractedLineItem(
                        line_number=len(items) + 1,
                        description=desc,
                        quantity=qty,
                        unit_price=unit_price,
                        tax_rate=tax_rate,
                        line_total=line_total,
                        confidence=conf,
                        bounding_box=row.bbox,
                    )
                )

        return items

    @classmethod
    def _extract_from_text_elements(
        cls,
        elements: List[LayoutElement],
        line_items_zone_ids: List[str],
    ) -> List[ExtractedLineItem]:
        """Fallback: Parse lines of text with description, qty, rate, amount patterns."""
        items: List[ExtractedLineItem] = []
        candidate_elements = [e for e in elements if e.id in line_items_zone_ids] if line_items_zone_ids else [
            e for e in elements if 0.25 <= e.normalized_bbox.ny1 <= 0.75
        ]

        # Row pattern: e.g. "1   Cloud Architecture Service   10   150.00   1500.00" or with @
        line_item_regex = re.compile(
            r"^(?:\d+[\.\s\t]+)?([A-Za-z][A-Za-z0-9\s\-_/&]+?)\s+(\d+(?:\.\d+)?)\s+[@]?\s*[\$€£₹]?(\d+(?:,\d{3})*(?:\.\d{2})?)\s+[@]?\s*[\$€£₹]?(\d+(?:,\d{3})*(?:\.\d{2})?)$"
        )

        for el in candidate_elements:
            txt = clean_text(el.text)
            if any(term in txt.lower() for term in ["item description", "qty rate amount", "subtotal", "total amount"]):
                continue

            match = line_item_regex.search(txt)
            if match:
                desc = match.group(1).strip()
                qty = float(match.group(2))
                unit_price = parse_monetary_amount(match.group(3))
                line_total = parse_monetary_amount(match.group(4))

                conf = 0.88
                if unit_price is not None and line_total is not None:
                    if abs(round(qty * unit_price, 2) - line_total) <= 0.05:
                        conf = 0.95

                items.append(
                    ExtractedLineItem(
                        line_number=len(items) + 1,
                        description=desc,
                        quantity=qty,
                        unit_price=unit_price,
                        tax_rate=None,
                        line_total=line_total,
                        confidence=conf,
                        bounding_box=el.bbox,
                    )
                )

        return items
