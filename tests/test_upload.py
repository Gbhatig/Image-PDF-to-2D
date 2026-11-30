"""Test file upload endpoint."""

from pathlib import Path
from fastapi.testclient import TestClient
from civil_cad.api.app import app
from civil_cad.tools.generate_sample import generate_sample_pdf

client = TestClient(app)


def test_upload_drawing_pdf(tmp_path):
    pdf_file = tmp_path / "test_sheet.pdf"
    generate_sample_pdf(pdf_file)

    with open(pdf_file, "rb") as f:
        resp = client.post(
            "/api/v1/upload",
            files={"file": ("test_sheet.pdf", f, "application/pdf")},
            data={"scale_x": "100", "scale_y": "100"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["filename"] == "test_sheet.pdf"
    assert data["dxf_download_url"].startswith("/api/v1/download/")
    assert data["counts"]["entities"] > 0
    assert len(data["entities"]) > 0


def test_download_uploaded_dxf(tmp_path):
    pdf_file = tmp_path / "test_sheet2.pdf"
    generate_sample_pdf(pdf_file)

    with open(pdf_file, "rb") as f:
        upload_resp = client.post(
            "/api/v1/upload",
            files={"file": ("test_sheet2.pdf", f, "application/pdf")},
        )
    assert upload_resp.status_code == 200
    dxf_url = upload_resp.json()["dxf_download_url"]

    download_resp = client.get(dxf_url)
    assert download_resp.status_code == 200
    assert len(download_resp.content) > 1000  # Valid DXF binary/text content
