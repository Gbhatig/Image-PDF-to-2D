"""API integration tests for Civil Drawing 2D Platform."""

from fastapi.testclient import TestClient
from uuid import uuid4
from civil_cad.api.app import app

client = TestClient(app)


def test_api_root():
    response = client.get("/")
    assert response.status_code == 200
    assert "Civil Drawing 2D Platform" in response.text


def test_api_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "Civil Drawing 2D Platform"
    assert data["status"] == "operational"


def test_sheet_registration_and_calibration():
    sheet_id = str(uuid4())
    sheet_payload = {
        "id": sheet_id,
        "document_id": "DRW-FOUNDATION-001",
        "revision": "B",
        "page_number": 1,
        "paper_size": "A1",
        "width_pt": 2383.94,
        "height_pt": 1683.78,
        "title_block_info": {"project": "Civil Site Layout"},
    }
    # Register sheet
    create_resp = client.post("/api/v1/sheets", json=sheet_payload)
    assert create_resp.status_code == 201

    # Calibrate view
    view_id = str(uuid4())
    calib_payload = {
        "scale_x": 100.0,
        "scale_y": 10.0,
        "model_units": "mm",
        "datum_elevation": 105.25,
    }
    calib_resp = client.post(f"/api/v1/views/{view_id}/calibrate", json=calib_payload)
    assert calib_resp.status_code == 200
    v_data = calib_resp.json()
    assert v_data["scale_ratio_x"] == 100.0
    assert v_data["scale_ratio_y"] == 10.0
    assert v_data["datum_elevation"] == 105.25


def test_generate_deliverables_endpoint():
    sheet_id = str(uuid4())
    client.post("/api/v1/sheets", json={
        "id": sheet_id,
        "document_id": "DRW-CULVERT-002",
        "revision": "0",
        "page_number": 1,
        "paper_size": "A2",
        "width_pt": 1683.78,
        "height_pt": 1190.55,
    })

    gen_resp = client.post("/api/v1/generate", json={
        "sheet_id": sheet_id,
        "formats": ["dxf", "pdf", "svg", "png"],
    })
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert gen_data["status"] == "completed"
    assert gen_data["deliverables"]["dxf"].endswith(".dxf")
    assert gen_data["deliverables"]["pdf"].endswith(".pdf")


def test_extract_ai_endpoint():
    sheet_id = str(uuid4())
    client.post("/api/v1/sheets", json={
        "id": sheet_id,
        "document_id": "KCC-D68-STR-114+257-MJBR-SUP-DWG-401.pdf",
        "revision": "0",
        "page_number": 1,
        "paper_size": "A1",
        "width_pt": 2383.94,
        "height_pt": 1683.78,
    })

    resp = client.post("/api/v1/extract_ai", json={"sheet_id": sheet_id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["counts"]["annotations"] > 15
    assert data["counts"]["chains_checked"] >= 2
    assert data["counts"]["conflicts_flagged"] == 0

    values = [a["parsed_value"] for a in data["annotations"] if a["parsed_value"] is not None]
    assert 80000.0 in values
    assert 40000.0 in values
    assert 13500.0 in values
    assert 10500.0 in values
    assert 2300.0 in values
    assert 220.0 in values
    assert 53.0 in values

