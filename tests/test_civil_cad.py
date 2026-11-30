"""Test Suite for Civil CAD 2D Platform."""

import pytest
import math
import numpy as np
from uuid import uuid4

from civil_cad.models.drawing_model import (
    Sheet,
    View,
    Entity,
    Annotation,
    AnnotationKind,
    EntityType,
    Point2D,
    BoundingBox,
    Unit,
    DrawingModel,
)
from civil_cad.pipeline.calibration import ViewCalibrator
from civil_cad.pipeline.geometry_cleanup import GeometryCleanupEngine
from civil_cad.pipeline.dimension_solver import (
    DimensionChainChecker,
    DimensionConstraintSolver,
)
from civil_cad.pipeline.dxf_exporter import DxfExporter


def test_view_calibration_standard_scale():
    """Test 1:100 scale conversion from PDF points to model mm."""
    # 72 PDF points = 1 inch = 25.4 mm on paper
    # At 1:100 scale, 25.4 mm on paper = 2540.0 mm in model
    bbox = BoundingBox(min_x=0, min_y=0, max_x=1000, max_y=1000)
    transform = ViewCalibrator.create_view_transform(
        view_boundary_pt=bbox,
        scale_x=100.0,
        model_units=Unit.MILLIMETERS,
    )

    pdf_pt = Point2D(x=72.0, y=144.0)
    model_pt = ViewCalibrator.pdf_pt_to_model(
        pt=pdf_pt,
        view_origin_pt=Point2D(x=0.0, y=0.0),
        transform=transform,
    )

    assert pytest.approx(model_pt.x, 0.01) == 2540.0
    assert pytest.approx(model_pt.y, 0.01) == 5080.0

    # Inverse round-trip
    back_to_pdf = ViewCalibrator.model_to_pdf_pt(
        model_pt=model_pt,
        view_origin_pt=Point2D(x=0.0, y=0.0),
        transform=transform,
    )
    assert pytest.approx(back_to_pdf.x, 0.01) == 72.0
    assert pytest.approx(back_to_pdf.y, 0.01) == 144.0


def test_independent_xy_scale_for_profiles():
    """Test civil long section with distorted horizontal and vertical scales (H=1:100, V=1:10)."""
    bbox = BoundingBox(min_x=0, min_y=0, max_x=1000, max_y=1000)
    transform = ViewCalibrator.create_view_transform(
        view_boundary_pt=bbox,
        scale_x=100.0,  # Horizontal
        scale_y=10.0,   # Vertical
        model_units=Unit.MILLIMETERS,
    )

    # 72 pt = 25.4 mm paper
    pdf_pt = Point2D(x=72.0, y=72.0)
    model_pt = ViewCalibrator.pdf_pt_to_model(
        pt=pdf_pt,
        view_origin_pt=Point2D(x=0.0, y=0.0),
        transform=transform,
    )

    assert pytest.approx(model_pt.x, 0.01) == 2540.0  # 25.4 * 100
    assert pytest.approx(model_pt.y, 0.01) == 254.0   # 25.4 * 10


def test_collinear_segment_merging():
    """Test merging fragmented line segments along a single line."""
    engine = GeometryCleanupEngine(snap_tolerance=0.5)

    # Line 1: (0, 0) to (100, 0)
    # Line 2: (100, 0) to (250, 0) (abutting)
    # Line 3: (250, 0) to (500, 0) (abutting)
    segments = [
        (Point2D(x=0, y=0), Point2D(x=100, y=0)),
        (Point2D(x=100, y=0), Point2D(x=250, y=0)),
        (Point2D(x=250, y=0), Point2D(x=500, y=0)),
    ]

    merged = engine.merge_collinear_segments(segments)
    assert len(merged) == 1
    assert pytest.approx(merged[0][0].x) == 0.0
    assert pytest.approx(merged[0][1].x) == 500.0


def test_arc_fitting():
    """Test circular arc fitting from 3 points on a known circle."""
    # Circle at (100, 100) with radius 50
    # 0 deg: (150, 100), 90 deg: (100, 150), 180 deg: (50, 100)
    p1 = Point2D(x=150.0, y=100.0)
    p2 = Point2D(x=100.0, y=150.0)
    p3 = Point2D(x=50.0, y=100.0)

    arc_data = GeometryCleanupEngine.fit_arc_from_points(p1, p2, p3)
    assert arc_data is not None
    assert pytest.approx(arc_data["center"].x, 0.01) == 100.0
    assert pytest.approx(arc_data["center"].y, 0.01) == 100.0
    assert pytest.approx(arc_data["radius"], 0.01) == 50.0


def test_dimension_chain_mismatch_detection():
    """Test exact example from review: 4000 + 4000 + 3950 vs 12000 leaves 50 mm flagged."""
    checker = DimensionChainChecker(tolerance_mm=1.0)
    sub_spans = [4000.0, 4000.0, 3950.0]
    overall_span = 12000.0

    result = checker.check_linear_chain("Grid Line 1-4", sub_spans, overall_span)

    assert result.is_valid is False
    assert pytest.approx(result.discrepancy, 0.01) == 50.0
    assert "Unexplained discrepancy of 50.00 mm" in result.flag_message


def test_dimension_constraint_solver_weighted_least_squares():
    """Test solver moving coordinates to satisfy verified printed dimensions."""
    solver = DimensionConstraintSolver()

    # Suppose scanned column positions are slightly noisy: [0.0, 3995.0, 8008.0]
    # Verified dimensions are 4000.0 and 4000.0
    initial_coords = np.array([0.0, 3995.0, 8008.0], dtype=np.float64)
    distance_targets = [
        (0, 1, 4000.0, 100.0),  # Target distance between 0 and 1 is 4000
        (1, 2, 4000.0, 100.0),  # Target distance between 1 and 2 is 4000
    ]

    optimized, report = solver.solve_1d_axis_positions(
        initial_coords=initial_coords,
        distance_targets=distance_targets,
        fixed_indices=[0],  # Fix grid 0 at origin
    )

    assert report.success is True
    assert pytest.approx(0.0, abs=0.1) == optimized[0]
    assert pytest.approx(4000.0, abs=0.1) == optimized[1]
    assert pytest.approx(8000.0, abs=0.1) == optimized[2]
    assert report.max_residual < 1.0


def test_dxf_exporter_and_override_report(tmp_path):
    """Test exporting clean DXF with layer setup and dimension override audit."""
    sheet = Sheet(
        document_id="DRW-CIV-001",
        revision="A",
        page_number=1,
        width_pt=841.0 * (72.0 / 25.4),
        height_pt=594.0 * (72.0 / 25.4),
    )
    view = View(
        sheet_id=sheet.id,
        name="Foundation Layout",
        boundary_on_sheet=BoundingBox(min_x=0, min_y=0, max_x=841, max_y=594),
        scale_ratio_x=100.0,
    )

    # Add a foundation footing line
    ent = Entity(
        view_id=view.id,
        entity_type=EntityType.LINE,
        layer="C-STRC-FNDN",
        coordinates=[Point2D(x=0.0, y=0.0), Point2D(x=4000.0, y=0.0)],
        lineweight=0.5,
    )

    # Add dimension annotation with deliberate override
    anno = Annotation(
        view_id=view.id,
        kind=AnnotationKind.LINEAR_DIMENSION,
        raw_text="4000",
        parsed_value=4000.0,
        text_position=Point2D(x=2000.0, y=200.0),
        dimension_line_pts=[Point2D(x=0.0, y=0.0), Point2D(x=3900.0, y=0.0)],  # 100 mm discrepancy
    )

    model = DrawingModel(
        sheet=sheet,
        views=[view],
        entities=[ent],
        annotations=[anno],
    )

    dxf_file = tmp_path / "test_output.dxf"
    exporter = DxfExporter()
    report = exporter.export(model, dxf_file)

    assert dxf_file.exists()
    assert report.exported_entities == 1
    # Check that the 100 mm override was caught
    assert len(report.dimension_overrides) == 1
    assert report.dimension_overrides[0]["discrepancy_mm"] == 100.0
