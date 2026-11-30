"""Tests for CAD Connector and Mathematical Bridge Engine."""

import math
from pathlib import Path
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from civil_cad.cad_connector import CadMathModel, CadConnector
from civil_cad.models.drawing_model import Point2D
from civil_cad.tools.generate_sample import create_sample_drawing_model
from civil_cad.api.app import app


client = TestClient(app)


def test_cad_math_affine_transform():
    """Verify affine coordinate mapping from paper mm to CAD WCS."""
    paper_pt = Point2D(x=100.0, y=50.0)
    datum_shift = Point2D(x=500000.0, y=200000.0)  # Standard civil Northing/Easting

    # 1. Scale 1:100 without rotation
    cad_pt = CadMathModel.paper_to_cad_wcs(
        paper_pt=paper_pt,
        scale_x=100.0,
        scale_y=100.0,
        datum_shift=datum_shift,
        rotation_rad=0.0,
    )
    assert cad_pt.x == pytest.approx(500000.0 + 10000.0)
    assert cad_pt.y == pytest.approx(200000.0 + 5000.0)

    # 2. Non-uniform scaling for long section (H=1:500, V=1:100)
    cad_pt_section = CadMathModel.paper_to_cad_wcs(
        paper_pt=paper_pt,
        scale_x=500.0,
        scale_y=100.0,
        datum_shift=Point2D(x=0.0, y=0.0),
        rotation_rad=0.0,
    )
    assert cad_pt_section.x == pytest.approx(50000.0)
    assert cad_pt_section.y == pytest.approx(5000.0)

    # 3. 90 degree counter-clockwise rotation (pi/2)
    cad_pt_rot = CadMathModel.paper_to_cad_wcs(
        paper_pt=Point2D(x=10.0, y=0.0),
        scale_x=1.0,
        scale_y=1.0,
        datum_shift=Point2D(x=0.0, y=0.0),
        rotation_rad=math.pi / 2.0,
    )
    assert cad_pt_rot.x == pytest.approx(0.0, abs=1e-5)
    assert cad_pt_rot.y == pytest.approx(10.0, abs=1e-5)


def test_cad_math_polyline_bulge():
    """Verify DXF bulge formula b = tan(Δθ / 4)."""
    # Quarter circle arc (sweep = pi/2)
    bulge_ccw = CadMathModel.calculate_polyline_bulge(0.0, math.pi / 2.0, is_clockwise=False)
    expected = math.tan(math.pi / 8.0)  # ~0.41421356
    assert bulge_ccw == pytest.approx(expected, rel=1e-5)

    # Clockwise arc should have negative bulge
    bulge_cw = CadMathModel.calculate_polyline_bulge(0.0, math.pi / 2.0, is_clockwise=True)
    assert bulge_cw == pytest.approx(-expected, rel=1e-5)

    # Semicircle arc (sweep = pi) -> tan(pi / 4) = 1.0
    bulge_semi = CadMathModel.calculate_polyline_bulge(0.0, math.pi, is_clockwise=False)
    assert bulge_semi == pytest.approx(1.0, rel=1e-5)


def test_cad_math_dimension_framing():
    """Verify dimension definition points and perpendicular normal calculation."""
    p1 = Point2D(x=0.0, y=0.0)
    p2 = Point2D(x=4000.0, y=0.0)

    framing = CadMathModel.compute_dimension_framing(p1, p2, offset_distance=300.0)
    assert framing["ext1"] == p1
    assert framing["ext2"] == p2
    # Normal to horizontal line pointing +Y
    assert framing["def_point"].x == pytest.approx(2000.0)
    assert framing["def_point"].y == pytest.approx(300.0)
    assert framing["text_midpoint"].y == pytest.approx(350.0)


def test_cad_connector_export(tmp_path: Path):
    """Verify CadConnector exports DXF with Paperspace layout and returns dispatch structure."""
    model = create_sample_drawing_model()
    target_dxf = tmp_path / "test_export.dxf"

    connector = CadConnector()
    # Mock open_in_cad dispatch to test export pipeline cleanly in headless testing
    orig_open = connector.open_in_cad
    try:
        connector.open_in_cad = lambda p: {"success": True, "mock": True, "target": str(p)}
        res = connector.export_and_launch(model, target_dxf)

        assert res["status"] == "success"
        assert target_dxf.exists()
        assert res["entities_exported"] > 0
        assert res["dimensions_exported"] > 0
        assert res["dispatch"]["success"] is True
    finally:
        connector.open_in_cad = orig_open


def test_api_open_in_cad_endpoint(monkeypatch, tmp_path: Path):
    """Verify /api/v1/open_in_cad endpoint returns download_url and dispatch info."""
    from civil_cad.cad_connector import CadConnector

    # Monkeypatch open_in_cad so it doesn't pop up AutoCAD in CI/headless
    monkeypatch.setattr(
        CadConnector,
        "open_in_cad",
        staticmethod(lambda p: {"success": True, "mock": True, "target": str(p)}),
    )

    resp = client.post("/api/v1/open_in_cad", json={})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert "download_url" in data
    assert "dxf_path" in data
    assert data["dispatch"]["success"] is True
