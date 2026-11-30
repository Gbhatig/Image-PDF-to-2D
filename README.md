# Civil Drawing 2D Platform (`civil-cad`)

A deterministic 2D CAD extraction, calibration, and DXF generation platform designed for civil engineering drawings.

## Key Principles
- **2D Geometry Core**: Replaces heavy 3D/BIM stacks with a deterministic 2D topological geometry kernel.
- **Master Deliverable**: High-precision, editable CAD DXF with native dimensions, layers, and blocks; SVG, PNG, and PDF are rendered directly from it.
- **Transparent Conflict Auditing**: Never silently spreads dimension discrepancies. Flags chains where sub-spans do not equal overall spans (e.g. $4000 + 4000 + 3950 \ne 12000$).
- **Permissive Open Source Licensing**: Built on `pypdfium2` (Apache-2.0 / BSD), `ezdxf` (MIT), `Shapely` (BSD-3), and `SciPy` (BSD-3).

---

## Installation

```bash
git clone <repo-url>
cd "pdf to CAD Drawing"
pip install -e .
```

---

## CLI Usage

### 1. Convert Drawing to CAD
Converts a civil drawing PDF or image into verified DXF, SVG, and PNG files:
```bash
civil-cad convert input_drawing.pdf -o output_dir --scale-x 100 --formats dxf,svg,png
```

For longitudinal profiles / cross-sections with distorted scales:
```bash
civil-cad convert road_profile.pdf -o output_dir --scale-x 500 --scale-y 50
```

### 2. Generate and Run Sample Test Sheet
Generates an A1 Reinforced Concrete Foundation & Column layout test sheet with columns, footings, rebar callouts, and an intentional $50\text{ mm}$ dimension conflict to verify the solver and conflict flagger:
```bash
civil-cad sample -o sample_run
```

### 3. Launch Interactive 2D Review Canvas Server
Starts the high-performance 2D WebGL/Canvas review server with source overlay:
```bash
civil-cad serve --host 127.0.0.1 --port 8000
```
Open your browser at `http://127.0.0.1:8000` to interact with the review canvas.

---

## 9-Stage Pipeline Architecture

```
PDF/Scan -> Ingestion -> View Calibration -> Vector Cleanup -> Annotation Parser -> Symbol Detector -> Dimension Associator -> Constraint Solver -> Review Canvas & DXF Exporter
```

1. **Ingestion**: Sandboxed PDF path & text extraction via `pypdfium2`.
2. **Calibration**: Multi-scale transform with independent $X$ & $Y$ axes and double-precision local origin.
3. **Geometry Cleanup**: Spatial hash vertex snapping, collinear segment merging, dashed linetype synthesis, and arc fitting.
4. **Annotation Parsing**: Regex & NLP classification for linear dims, radial callouts, RL/elevation, gradients, and rebar.
5. **Symbol Detection**: RT-DETR detection for columns, section marks, and level datums.
6. **Association & Chain Checking**: Links dimension text to closest geometry and checks cumulative spans against overall dimensions.
7. **Constraint Solving**: Weighted least squares ($w_{\text{dim}} = 100.0$) via SciPy to enforce printed dimensions.
8. **Review Screen**: 2D WebGL review canvas with source overlay and opacity slider.
9. **CAD Generation**: Production DXF written by `ezdxf` with native `DIMENSION`, `LWPOLYLINE`, `HATCH`, and `TEXT` entities.

---

## Test Suite

```bash
$env:PYTHONPATH="src"
pytest tests/ -v
```
