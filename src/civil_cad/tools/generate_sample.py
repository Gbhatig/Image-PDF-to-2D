"""Synthetic Civil Drawing Generator for Testing & Demos.

Generates:
1. Standard valid PDF vector drawing with grid lines, concrete footings,
   columns, dimensions, and callouts (including deliberate 50mm chain conflict).
2. Corresponding canonical DrawingModel for unit & integration testing.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4
from typing import Tuple

from civil_cad.models.drawing_model import (
    Sheet,
    View,
    Entity,
    Annotation,
    AnnotationKind,
    EntityType,
    Point2D,
    BoundingBox,
    DrawingModel,
)


def create_sample_drawing_model() -> DrawingModel:
    """Creates a canonical DrawingModel of an RC Foundation & Column Layout."""
    sheet = Sheet(
        document_id="DRW-CIV-FOUNDATION-001",
        revision="A",
        page_number=1,
        paper_size="A1",
        width_pt=841.0 * (72.0 / 25.4),
        height_pt=594.0 * (72.0 / 25.4),
        title_block_info={
            "project": "Metropolitan Civil Infrastructure",
            "title": "Foundation & Column General Arrangement Plan",
            "scale": "1:100",
            "status": "Tender / Verified",
        },
    )

    view = View(
        sheet_id=sheet.id,
        name="Foundation GA Plan",
        boundary_on_sheet=BoundingBox(min_x=50.0, min_y=50.0, max_x=2300.0, max_y=1600.0),
        scale_ratio_x=100.0,
        scale_ratio_y=100.0,
        datum_elevation=105.250,
    )

    entities = []

    # Grids: X = [0, 4000, 8000, 11950], Y = [0, 4000, 8000]
    # (Notice 11950 creates the 50mm discrepancy against 12000 overall)
    gx_coords = [0.0, 4000.0, 8000.0, 11950.0]
    gy_coords = [0.0, 4000.0, 8000.0]

    # Grid Lines
    for gx in gx_coords:
        entities.append(
            Entity(
                view_id=view.id,
                entity_type=EntityType.LINE,
                layer="C-GRID-LINE",
                linetype="CENTER",
                lineweight=0.18,
                coordinates=[Point2D(x=gx, y=-1000.0), Point2D(x=gx, y=9000.0)],
            )
        )
    for gy in gy_coords:
        entities.append(
            Entity(
                view_id=view.id,
                entity_type=EntityType.LINE,
                layer="C-GRID-LINE",
                linetype="CENTER",
                lineweight=0.18,
                coordinates=[Point2D(x=-1000.0, y=gy), Point2D(x=13000.0, y=gy)],
            )
        )

    # Footings (1200 x 1200 mm) & Columns (400 x 400 mm)
    for ix, gx in enumerate(gx_coords):
        for iy, gy in enumerate(gy_coords):
            # Footing outline
            fx1, fy1 = gx - 600.0, gy - 600.0
            fx2, fy2 = gx + 600.0, gy + 600.0
            entities.append(
                Entity(
                    view_id=view.id,
                    entity_type=EntityType.POLYLINE,
                    layer="C-STRC-FNDN",
                    lineweight=0.50,
                    coordinates=[
                        Point2D(x=fx1, y=fy1),
                        Point2D(x=fx2, y=fy1),
                        Point2D(x=fx2, y=fy2),
                        Point2D(x=fx1, y=fy2),
                    ],
                    parameters={"is_closed": True},
                )
            )

            # Column outline
            cx1, cy1 = gx - 200.0, gy - 200.0
            cx2, cy2 = gx + 200.0, gy + 200.0
            entities.append(
                Entity(
                    view_id=view.id,
                    entity_type=EntityType.POLYLINE,
                    layer="C-STRC-COLS",
                    lineweight=0.60,
                    coordinates=[
                        Point2D(x=cx1, y=cy1),
                        Point2D(x=cx2, y=cy1),
                        Point2D(x=cx2, y=cy2),
                        Point2D(x=cx1, y=cy2),
                    ],
                    parameters={"is_closed": True},
                )
            )

    # Annotations
    annotations = [
        # Sub-span dimensions along Grid 1-4
        Annotation(
            view_id=view.id,
            kind=AnnotationKind.LINEAR_DIMENSION,
            raw_text="4000",
            parsed_value=4000.0,
            text_position=Point2D(x=2000.0, y=-500.0),
            dimension_line_pts=[Point2D(x=0.0, y=-500.0), Point2D(x=4000.0, y=-500.0)],
        ),
        Annotation(
            view_id=view.id,
            kind=AnnotationKind.LINEAR_DIMENSION,
            raw_text="4000",
            parsed_value=4000.0,
            text_position=Point2D(x=6000.0, y=-500.0),
            dimension_line_pts=[Point2D(x=4000.0, y=-500.0), Point2D(x=8000.0, y=-500.0)],
        ),
        Annotation(
            view_id=view.id,
            kind=AnnotationKind.LINEAR_DIMENSION,
            raw_text="3950",
            parsed_value=3950.0,
            text_position=Point2D(x=9975.0, y=-500.0),
            dimension_line_pts=[Point2D(x=8000.0, y=-500.0), Point2D(x=11950.0, y=-500.0)],
        ),
        # Overall span dimension (conflicts with 4000+4000+3950 = 11950)
        Annotation(
            view_id=view.id,
            kind=AnnotationKind.LINEAR_DIMENSION,
            raw_text="12000",
            parsed_value=12000.0,
            text_position=Point2D(x=6000.0, y=-900.0),
            dimension_line_pts=[Point2D(x=0.0, y=-900.0), Point2D(x=12000.0, y=-900.0)],
        ),
        # Reduced Level callout
        Annotation(
            view_id=view.id,
            kind=AnnotationKind.REDUCED_LEVEL,
            raw_text="RL +105.250",
            parsed_value=105.250,
            text_position=Point2D(x=-500.0, y=8500.0),
        ),
        # Rebar specification
        Annotation(
            view_id=view.id,
            kind=AnnotationKind.REBAR_CALLOUT,
            raw_text="4-T16-01-200",
            parsed_value=16.0,
            text_position=Point2D(x=500.0, y=500.0),
        ),
    ]

    return DrawingModel(
        sheet=sheet,
        views=[view],
        entities=entities,
        annotations=annotations,
    )


def generate_sample_pdf(output_path: Path) -> Path:
    """Generates a valid standalone PDF containing vector paths and text."""
    # Standard PDF 1.4 syntax
    stream_lines = [
        "0 0 0 RG",
        "0.5 w",
        # Draw border
        "20 20 801 554 re S",
        # Draw sample grid lines
        "1 0 0 RG",
        "100 150 m 700 150 l S",
        "100 300 m 700 300 l S",
        "100 450 m 700 450 l S",
        "250 80 m 250 500 l S",
        "450 80 m 450 500 l S",
        "650 80 m 650 500 l S",
        # Footing boxes
        "0 0.7 0 RG",
        "1 w",
        "220 120 60 60 re S",
        "420 120 60 60 re S",
        "620 120 60 60 re S",
        "220 270 60 60 re S",
        "420 270 60 60 re S",
        "620 270 60 60 re S",
        # Text annotations
        "0 0 0 rg",
        "BT",
        "/F1 10 Tf",
        "235 95 Td (4000) Tj",
        "200 0 Td (4000) Tj",
        "200 0 Td (3950) Tj",
        "ET",
        "BT",
        "/F1 12 Tf",
        "330 65 Td (12000) Tj",
        "ET",
        "BT",
        "/F1 9 Tf",
        "100 520 Td (RL +105.250) Tj",
        "230 190 Td (4-T16-01-200) Tj",
        "ET",
    ]
    stream_content = "\n".join(stream_lines).encode("latin1")
    stream_len = len(stream_content)

    body = f"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 841 594] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj
4 0 obj << /Length {stream_len} >> stream
""".encode("latin1") + stream_content + b"""
endstream endobj
5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
"""

    # Calculate xref
    xref_offset = len(body)
    xref_table = """xref
0 6
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000244 00000 n 
"""
    # Find offsets of objects
    offsets = [9, 58, 115, 244, 244 + stream_len + 35]
    xref = "xref\n0 6\n0000000000 65535 f \n"
    for off in offsets:
        xref += f"{off:010d} 00000 n \n"

    trailer = f"""trailer << /Size 6 /Root 1 0 R >>
startxref
{xref_offset}
%%EOF
"""
    full_pdf = body + xref.encode("latin1") + trailer.encode("latin1")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(full_pdf)
    return output_path
