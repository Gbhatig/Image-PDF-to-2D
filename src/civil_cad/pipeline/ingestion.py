"""PDF Ingestion & Vector Path Extractor using pypdfium2.

Complies with Apache-2.0 / BSD licensing (avoiding AGPL).
Extracts:
1. Native vector path segments (lines, polylines, beziers).
2. Embedded text objects with bounding boxes and font sizes.
3. High-resolution raster tiles for visual overlay and OCR.
4. Sheet dimensions in PDF points (72 pt/inch).
"""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional
from uuid import uuid4
from PIL import Image

try:
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfraw
except ImportError:
    pdfium = None
    pdfraw = None

from civil_cad.models.drawing_model import (
    Sheet,
    Point2D,
    BoundingBox,
    SourceTrace,
)


class ExtractedRawPath:
    """Raw vector stroke or fill extracted from a PDF page."""

    def __init__(
        self,
        points: List[Point2D],
        is_closed: bool = False,
        stroke_color: Optional[Tuple[float, float, float]] = None,
        fill_color: Optional[Tuple[float, float, float]] = None,
        line_width: float = 1.0,
        pdf_path_index: int = 0,
        segment_types: Optional[List[int]] = None,
    ):
        self.points = points
        self.is_closed = is_closed
        self.stroke_color = stroke_color
        self.fill_color = fill_color
        self.line_width = line_width
        self.pdf_path_index = pdf_path_index
        self.segment_types = segment_types or []

    @property
    def bbox(self) -> BoundingBox:
        if not self.points:
            return BoundingBox(min_x=0, min_y=0, max_x=0, max_y=0)
        xs = [p.x for p in self.points]
        ys = [p.y for p in self.points]
        return BoundingBox(min_x=min(xs), min_y=min(ys), max_x=max(xs), max_y=max(ys))


class ExtractedRawText:
    """Raw text character or word extracted from a PDF page."""

    def __init__(
        self,
        text: str,
        bbox: BoundingBox,
        font_size: float = 10.0,
        rotation_deg: float = 0.0,
    ):
        self.text = text
        self.bbox = bbox
        self.font_size = font_size
        self.rotation_deg = rotation_deg


class PdfIngestionResult:
    """Container for all raw extracted page assets."""

    def __init__(
        self,
        sheet: Sheet,
        raw_paths: List[ExtractedRawPath],
        raw_texts: List[ExtractedRawText],
        page_image: Optional[Image.Image] = None,
    ):
        self.sheet = sheet
        self.raw_paths = raw_paths
        self.raw_texts = raw_texts
        self.page_image = page_image


class PdfIngestionEngine:
    """Extracts vector paths, text, and raster renders from drawing PDFs."""

    def __init__(self, render_dpi: int = 300):
        self.render_dpi = render_dpi

    def ingest_page(
        self,
        pdf_path: Path,
        page_index: int = 0,
        document_id: Optional[str] = None,
        revision: str = "0",
    ) -> PdfIngestionResult:
        """Parses a single sheet from a PDF document.

        Args:
            pdf_path: Path to the input PDF file.
            page_index: 0-indexed page number.
            document_id: Optional identifier (defaults to file stem).
            revision: Drawing revision string.

        Returns:
            PdfIngestionResult containing Sheet model and extracted vector/text data.
        """
        if pdfium is None:
            raise RuntimeError("pypdfium2 is not installed.")

        doc_id = document_id or pdf_path.stem
        pdf = pdfium.PdfDocument(str(pdf_path))
        page = pdf.get_page(page_index)

        width_pt, height_pt = page.get_size()
        sheet = Sheet(
            document_id=doc_id,
            revision=revision,
            page_number=page_index + 1,
            paper_size=self._determine_paper_size(width_pt, height_pt),
            width_pt=float(width_pt),
            height_pt=float(height_pt),
        )

        # 1. Render raster image for visual overlay and review
        scale = self.render_dpi / 72.0
        bitmap = page.render(scale=scale)
        pil_image = bitmap.to_pil()

        # 2. Extract text page objects
        raw_texts: List[ExtractedRawText] = []
        text_page = page.get_textpage()
        num_chars = text_page.count_chars()

        current_word = []
        current_bbox: Optional[BoundingBox] = None
        for i in range(num_chars):
            char = text_page.get_text_range(i, 1)
            rect = text_page.get_charbox(i)  # (left, bottom, right, top)
            if not char or char.isspace():
                if current_word and current_bbox:
                    raw_texts.append(
                        ExtractedRawText(
                            text="".join(current_word),
                            bbox=current_bbox,
                        )
                    )
                    current_word = []
                    current_bbox = None
                continue

            current_word.append(char)
            c_bbox = BoundingBox(
                min_x=rect[0],
                min_y=rect[1],
                max_x=rect[2],
                max_y=rect[3],
            )
            if current_bbox is None:
                current_bbox = c_bbox
            else:
                current_bbox = BoundingBox(
                    min_x=min(current_bbox.min_x, c_bbox.min_x),
                    min_y=min(current_bbox.min_y, c_bbox.min_y),
                    max_x=max(current_bbox.max_x, c_bbox.max_x),
                    max_y=max(current_bbox.max_y, c_bbox.max_y),
                )

        if current_word and current_bbox:
            raw_texts.append(
                ExtractedRawText(
                    text="".join(current_word),
                    bbox=current_bbox,
                )
            )

        # 3. Extract real vector path objects & segments
        raw_paths: List[ExtractedRawPath] = []
        c_x = ctypes.c_float()
        c_y = ctypes.c_float()

        for idx, obj in enumerate(page.get_objects()):
            if obj.type == 2:  # FPDF_PAGEOBJ_PATH
                path_raw = obj.raw
                try:
                    num_segs = pdfraw.FPDFPath_CountSegments(path_raw)
                except Exception:
                    num_segs = 0

                pts: List[Point2D] = []
                seg_types: List[int] = []
                is_closed = False

                for s_idx in range(num_segs):
                    seg = pdfraw.FPDFPath_GetPathSegment(path_raw, s_idx)
                    if not seg:
                        continue
                    pdfraw.FPDFPathSegment_GetPoint(seg, ctypes.byref(c_x), ctypes.byref(c_y))
                    s_type = pdfraw.FPDFPathSegment_GetType(seg)
                    is_c = bool(pdfraw.FPDFPathSegment_GetClose(seg))
                    if is_c:
                        is_closed = True
                    pts.append(Point2D(x=float(c_x.value), y=float(c_y.value)))
                    seg_types.append(int(s_type))

                # If no raw segments were parsed, fallback to object bounds
                if not pts:
                    bounds = obj.get_bounds()
                    pts = [
                        Point2D(x=bounds[0], y=bounds[1]),
                        Point2D(x=bounds[2], y=bounds[3]),
                    ]

                raw_paths.append(
                    ExtractedRawPath(
                        points=pts,
                        is_closed=is_closed,
                        pdf_path_index=idx,
                        segment_types=seg_types,
                    )
                )

        return PdfIngestionResult(
            sheet=sheet,
            raw_paths=raw_paths,
            raw_texts=raw_texts,
            page_image=pil_image,
        )

    @staticmethod
    def _determine_paper_size(width_pt: float, height_pt: float) -> str:
        """Matches sheet dimensions in PDF points to standard ISO sizes."""
        long_edge = max(width_pt, height_pt)
        if long_edge > 2800:
            return "A0"
        elif long_edge > 2000:
            return "A1"
        elif long_edge > 1400:
            return "A2"
        elif long_edge > 1000:
            return "A3"
        elif long_edge > 700:
            return "A4"
        return "CUSTOM"
