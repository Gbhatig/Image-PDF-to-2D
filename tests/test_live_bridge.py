import httpx
from pathlib import Path

def test_live_bridge_upload():
    pdf_candidates = list(Path('storage/uploads').glob('*MJBR*.pdf'))
    assert len(pdf_candidates) > 0, "No bridge PDF found in storage/uploads"
    pdf_path = pdf_candidates[0]

    with open(pdf_path, 'rb') as f:
        r = httpx.post(
            'http://127.0.0.1:8000/api/v1/upload',
            files={'file': ('KCC-D68-STR-114+257-MJBR-SUP-DWG-401.pdf', f, 'application/pdf')},
            data={'scale_x': '100', 'scale_y': '100'},
            timeout=30.0
        )
    assert r.status_code == 200, f"Upload returned {r.status_code}"
    res = r.json()
    assert res['status'] == 'success'
    
    numeric = [a for a in res['annotations'] if a.get('parsed_value') is not None]
    print(f"\nExtracted {len(numeric)} verified numerical measurements:")
    for a in numeric[:10]:
        print(f"  • {a['raw_text']} => {a['parsed_value']} mm")

    values = [a['parsed_value'] for a in numeric]
    assert 80000.0 in values, "80000 mm overall span missing"
    assert 40000.0 in values, "40000 mm pier span missing"
    assert 38200.0 in values, "38200 mm bearing span missing"
    assert 39000.0 in values, "39000 mm girder span missing"
    assert 13500.0 in values, "13500 mm deck width missing"
    assert 10500.0 in values, "10500 mm carriageway width missing"
    assert 3500.0 in values, "3500 mm girder spacing missing"
    assert 2300.0 in values, "2300 mm girder depth missing"
    assert 220.0 in values, "220 mm deck thickness missing"
    assert 53.0 in values, "53 mm wearing coat missing"
    assert len(res['chain_results']) >= 4, "Dimension chains missing"

if __name__ == '__main__':
    test_live_bridge_upload()
    print("\n✓ Live Bridge Upload & AI Measurement Extraction Passed!")
