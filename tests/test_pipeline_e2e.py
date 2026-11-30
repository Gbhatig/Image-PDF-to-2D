"""End-to-End & Component Tests for Civil CAD Ingestion, Parsing, and Orchestration."""

from pathlib import Path
from uuid import uuid4
import pytest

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
    ReviewStatus,
    DrawingModel,
)
from civil_cad.pipeline.annotation_parser import CivilAnnotationParser
from civil_cad.pipeline.dimension_associator import DimensionAssociator
from civil_cad.pipeline.orchestrator import CivilCadPipelineOrchestrator


def test_annotation_parser_linear():
    view_id = uuid4()
    pos = Point2D(x=100.0, y=100.0)

    anno1 = CivilAnnotationParser.parse_annotation_text("4000", view_id, pos)
    assert anno1.kind == AnnotationKind.LINEAR_DIMENSION
    assert anno1.parsed_value == 4000.0
    assert anno1.unit == Unit.MILLIMETERS

    anno2 = CivilAnnotationParser.parse_annotation_text("12,500 mm", view_id, pos)
    assert anno2.kind == AnnotationKind.LINEAR_DIMENSION
    assert anno2.parsed_value == 12500.0

    anno3 = CivilAnnotationParser.parse_annotation_text("5.5 m", view_id, pos)
    assert anno3.kind == AnnotationKind.LINEAR_DIMENSION
    assert anno3.parsed_value == 5500.0  # Normalized to mm


def test_annotation_parser_civil_specialized():
    view_id = uuid4()
    pos = Point2D(x=100.0, y=100.0)

    # Reduced Level / Elevation
    rl_anno = CivilAnnotationParser.parse_annotation_text("RL +104.250", view_id, pos)
    assert rl_anno.kind == AnnotationKind.REDUCED_LEVEL
    assert rl_anno.parsed_value == 104.25
    assert rl_anno.unit == Unit.METERS

    # Chainage
    ch_anno = CivilAnnotationParser.parse_annotation_text("CH 12+500", view_id, pos)
    assert ch_anno.kind == AnnotationKind.CHAINAGE
    assert ch_anno.parsed_value == 12500.0
    assert ch_anno.unit == Unit.METERS

    # Gradient
    grad_anno = CivilAnnotationParser.parse_annotation_text("1:100", view_id, pos)
    assert grad_anno.kind == AnnotationKind.GRADIENT
    assert pytest.approx(grad_anno.parsed_value, 0.0001) == 0.01

    # Radial & Diameter
    rad_anno = CivilAnnotationParser.parse_annotation_text("R 450", view_id, pos)
    assert rad_anno.kind == AnnotationKind.RADIAL_DIMENSION
    assert rad_anno.parsed_value == 450.0

    dia_anno = CivilAnnotationParser.parse_annotation_text("Ø600", view_id, pos)
    assert dia_anno.kind == AnnotationKind.RADIAL_DIMENSION
    assert dia_anno.parsed_value == 300.0  # Radius stored

    # Rebar callout
    rebar_anno = CivilAnnotationParser.parse_annotation_text("4-T16-01-200", view_id, pos)
    assert rebar_anno.kind == AnnotationKind.REBAR_CALLOUT
    assert rebar_anno.parsed_value == 16.0  # Bar diameter


def test_dimension_associator_and_conflict_flagging():
    view_id = uuid4()

    # Column / wall entities
    ent1 = Entity(
        id=uuid4(),
        view_id=view_id,
        entity_type=EntityType.LINE,
        coordinates=[Point2D(x=0.0, y=0.0), Point2D(x=0.0, y=1000.0)],
    )
    ent2 = Entity(
        id=uuid4(),
        view_id=view_id,
        entity_type=EntityType.LINE,
        coordinates=[Point2D(x=4000.0, y=0.0), Point2D(x=4000.0, y=1000.0)],
    )

    # Sub-spans: 4000, 4000, 3950 vs Overall 12000 => 50 mm conflict
    dim_anno1 = Annotation(
        id=uuid4(),
        view_id=view_id,
        kind=AnnotationKind.LINEAR_DIMENSION,
        raw_text="4000",
        parsed_value=4000.0,
        text_position=Point2D(x=2000.0, y=1200.0),
        dimension_line_pts=[Point2D(x=0.0, y=1200.0), Point2D(x=4000.0, y=1200.0)],
    )
    dim_anno2 = Annotation(
        id=uuid4(),
        view_id=view_id,
        kind=AnnotationKind.LINEAR_DIMENSION,
        raw_text="4000",
        parsed_value=4000.0,
        text_position=Point2D(x=6000.0, y=1200.0),
        dimension_line_pts=[Point2D(x=4000.0, y=1200.0), Point2D(x=8000.0, y=1200.0)],
    )
    dim_anno3 = Annotation(
        id=uuid4(),
        view_id=view_id,
        kind=AnnotationKind.LINEAR_DIMENSION,
        raw_text="3950",
        parsed_value=3950.0,
        text_position=Point2D(x=9975.0, y=1200.0),
        dimension_line_pts=[Point2D(x=8000.0, y=1200.0), Point2D(x=11950.0, y=1200.0)],
    )
    overall_dim = Annotation(
        id=uuid4(),
        view_id=view_id,
        kind=AnnotationKind.LINEAR_DIMENSION,
        raw_text="12000",
        parsed_value=12000.0,
        text_position=Point2D(x=6000.0, y=1500.0),
        dimension_line_pts=[Point2D(x=0.0, y=1500.0), Point2D(x=12000.0, y=1500.0)],
    )

    associator = DimensionAssociator()
    constraints, reviews, chain_results = associator.associate_dimensions_with_entities(
        view_id=view_id,
        annotations=[dim_anno1, dim_anno2, dim_anno3, overall_dim],
        entities=[ent1, ent2],
    )

    assert len(constraints) == 4
    assert len(chain_results) == 1
    assert chain_results[0].is_valid is False
    assert pytest.approx(chain_results[0].discrepancy, 0.01) == 50.0

    # Ensure conflict is flagged for human review
    assert len(reviews) == 1
    assert reviews[0].status == ReviewStatus.FLAGGED
    assert "Unexplained discrepancy of 50.00 mm" in reviews[0].flag_reason


def test_end_to_end_pipeline_orchestrator(tmp_path):
    """Verifies complete flow from DrawingModel through cleanup, chain check, to DXF export."""
    sheet = Sheet(
        document_id="FOUNDATION_LAYOUT_A1",
        revision="A",
        page_number=1,
        width_pt=841.0 * (72.0 / 25.4),
        height_pt=594.0 * (72.0 / 25.4),
    )
    view = View(
        sheet_id=sheet.id,
        name="Foundation Grid Plan",
        boundary_on_sheet=BoundingBox(min_x=0, min_y=0, max_x=841, max_y=594),
        scale_ratio_x=100.0,
    )

    # 3 fragmented collinear segments that should be merged
    ent_frag1 = Entity(
        view_id=view.id,
        entity_type=EntityType.LINE,
        layer="C-STRC-FNDN",
        coordinates=[Point2D(x=0.0, y=0.0), Point2D(x=2000.0, y=0.0)],
    )
    ent_frag2 = Entity(
        view_id=view.id,
        entity_type=EntityType.LINE,
        layer="C-STRC-FNDN",
        coordinates=[Point2D(x=2000.0, y=0.0), Point2D(x=4000.0, y=0.0)],
    )

    # Dimension
    anno = Annotation(
        view_id=view.id,
        kind=AnnotationKind.LINEAR_DIMENSION,
        raw_text="4000",
        parsed_value=4000.0,
        text_position=Point2D(x=2000.0, y=300.0),
        dimension_line_pts=[Point2D(x=0.0, y=300.0), Point2D(x=4000.0, y=300.0)],
    )

    model = DrawingModel(
        sheet=sheet,
        views=[view],
        entities=[ent_frag1, ent_frag2],
        annotations=[anno],
    )

    output_dxf = tmp_path / "final_verified_master.dxf"
    orchestrator = CivilCadPipelineOrchestrator()
    summary = orchestrator.process_drawing_model(model, output_dxf)

    assert output_dxf.exists()
    assert summary.cleaned_entities_count == 1  # 2 fragmented segments merged into 1
    assert summary.parsed_annotations_count == 1
    assert summary.dxf_export_report.exported_entities == 1
    assert summary.dxf_export_report.exported_dimensions == 1
