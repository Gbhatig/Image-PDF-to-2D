"""Calibration and Multi-Scale Coordinate Management for Civil Drawings.

Civil drawings routinely feature:
1. Multiple views on one sheet (e.g., 1:100 general plan beside 1:10 or 1:20 details).
2. Distorted scales in profiles / long sections (e.g., H = 1:500, V = 1:50).
3. Coordinate datums with large offsets (e.g., Easting: 500,000 m, Northing: 4,000,000 m).
   To prevent precision loss in 32-bit GPU/renderers, coordinates are calculated
   using double precision with a local origin shift.
"""

from typing import Tuple, Optional
from civil_cad.models.drawing_model import Point2D, BoundingBox, Transform2D, Unit


PDF_POINT_TO_MM = 25.4 / 72.0  # 1 PDF pt = 0.352777778 mm
MM_TO_PDF_POINT = 72.0 / 25.4


class ViewCalibrator:
    """Calculates transformation matrices between PDF sheet points and real-world CAD model units."""

    @staticmethod
    def pdf_pt_to_paper_mm(pt: Point2D) -> Point2D:
        """Converts raw PDF point coordinates (72 dpi) to physical paper mm."""
        return Point2D(x=pt.x * PDF_POINT_TO_MM, y=pt.y * PDF_POINT_TO_MM)

    @staticmethod
    def paper_mm_to_pdf_pt(pt: Point2D) -> Point2D:
        """Converts physical paper mm to raw PDF point coordinates."""
        return Point2D(x=pt.x * MM_TO_PDF_POINT, y=pt.y * MM_TO_PDF_POINT)

    @classmethod
    def create_view_transform(
        cls,
        view_boundary_pt: BoundingBox,
        scale_x: float,
        scale_y: Optional[float] = None,
        model_units: Unit = Unit.MILLIMETERS,
        local_origin_shift: Optional[Point2D] = None,
        rotation_rad: float = 0.0,
    ) -> Transform2D:
        """Generates a Transform2D for a view on a sheet.

        Args:
            view_boundary_pt: Boundary on the sheet in PDF points.
            scale_x: Scale denominator for horizontal axis (e.g. 100 for 1:100).
            scale_y: Scale denominator for vertical axis (e.g. 10 for 1:10). If None, scale_x is used.
            model_units: Target model unit (default mm).
            local_origin_shift: Optional coordinate shift to prevent large coordinate jitter.
            rotation_rad: View rotation in radians.

        Returns:
            Transform2D calibrated for paper mm -> model units.
        """
        sy = scale_y if scale_y is not None else scale_x

        # Unit conversion multiplier from paper mm to model units
        if model_units == Unit.MILLIMETERS:
            unit_factor = 1.0
        elif model_units == Unit.METERS:
            unit_factor = 0.001
        elif model_units == Unit.CENTIMETERS:
            unit_factor = 0.1
        else:
            unit_factor = 1.0

        # Transform scales: 1 mm on paper represents (scale * unit_factor) in model units
        sx_effective = scale_x * unit_factor
        sy_effective = sy * unit_factor

        off_x = local_origin_shift.x if local_origin_shift else 0.0
        off_y = local_origin_shift.y if local_origin_shift else 0.0

        return Transform2D(
            scale_x=sx_effective,
            scale_y=sy_effective,
            offset_x=off_x,
            offset_y=off_y,
            rotation_rad=rotation_rad,
        )

    @classmethod
    def pdf_pt_to_model(
        cls,
        pt: Point2D,
        view_origin_pt: Point2D,
        transform: Transform2D,
    ) -> Point2D:
        """Transforms a coordinate from PDF points (relative to view origin) to real-world model coordinates."""
        # Step 1: Relative to view origin on sheet
        rel_pt = Point2D(x=pt.x - view_origin_pt.x, y=pt.y - view_origin_pt.y)
        # Step 2: Convert to paper mm
        paper_pt = cls.pdf_pt_to_paper_mm(rel_pt)
        # Step 3: Apply transform to model units
        return transform.apply(paper_pt)

    @classmethod
    def model_to_pdf_pt(
        cls,
        model_pt: Point2D,
        view_origin_pt: Point2D,
        transform: Transform2D,
    ) -> Point2D:
        """Inverse transform from real-world model coordinates to sheet PDF points."""
        paper_pt = transform.inverse(model_pt)
        rel_pt = cls.paper_mm_to_pdf_pt(paper_pt)
        return Point2D(x=rel_pt.x + view_origin_pt.x, y=rel_pt.y + view_origin_pt.y)
