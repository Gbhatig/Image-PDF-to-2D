"""Core 2D Drawing Data Models.

Replaces the 3D BIM intermediate representation with a strictly 2D civil drawing
model conforming to the 9-stage extraction & verification pipeline.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID, uuid4
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class Unit(str, Enum):
    """Measurement units supported in civil drafting."""
    MILLIMETERS = "mm"
    METERS = "m"
    CENTIMETERS = "cm"
    INCHES = "in"
    FEET = "ft"
    PDF_POINTS = "pt"
    PIXELS = "px"


class ViewType(str, Enum):
    """Civil drawing view categories."""
    PLAN = "plan"
    LONG_SECTION = "long_section"
    CROSS_SECTION = "cross_section"
    DETAIL = "detail"
    ELEVATION = "elevation"
    SCHEDULE = "schedule"
    TITLE_BLOCK = "title_block"
    NOT_TO_SCALE = "not_to_scale"


class EntityType(str, Enum):
    """Geometric entity classifications."""
    LINE = "line"
    POLYLINE = "polyline"
    ARC = "arc"
    CIRCLE = "circle"
    ELLIPSE = "ellipse"
    HATCH = "hatch"
    TEXT = "text"
    BLOCK_REFERENCE = "block_reference"
    GRID_LINE = "grid_line"


class AnnotationKind(str, Enum):
    """Engineering annotation types."""
    LINEAR_DIMENSION = "linear_dimension"
    RADIAL_DIMENSION = "radial_dimension"
    ANGULAR_DIMENSION = "angular_dimension"
    REDUCED_LEVEL = "reduced_level"      # Elevation / datum callout
    GRADIENT = "gradient"                # Slope (e.g. 1:100, 2%)
    CHAINAGE = "chainage"                # Stationing (e.g. CH 12+500)
    COORDINATE = "coordinate"            # Northing & Easting
    REBAR_CALLOUT = "rebar_callout"      # e.g. 4-T16-01-200
    SECTION_MARKER = "section_marker"    # Cut line identifier (A-A)
    GENERAL_NOTE = "general_note"


class ConstraintType(str, Enum):
    """Geometric and dimensional constraints."""
    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"
    PARALLEL = "parallel"
    PERPENDICULAR = "perpendicular"
    COINCIDENT = "coincident"
    COLINEAR = "colinear"
    DISTANCE_EQUAL = "distance_equal"
    DIMENSION_TARGET = "dimension_target"
    RADIUS_TARGET = "radius_target"
    ANGLE_TARGET = "angle_target"


class ReviewStatus(str, Enum):
    """Human-in-the-loop verification status."""
    PENDING = "pending"
    AUTO_VERIFIED = "auto_verified"
    FLAGGED = "flagged"
    MANUALLY_VERIFIED = "manually_verified"
    REJECTED = "rejected"
    MODIFIED = "modified"


class Point2D(BaseModel):
    """2D coordinate in double precision."""
    x: float
    y: float

    def to_tuple(self) -> Tuple[float, float]:
        return (self.x, self.y)


class BoundingBox(BaseModel):
    """Axis-aligned bounding box."""
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y


class Transform2D(BaseModel):
    """2D transformation from sheet/PDF coordinates (pt) to world/model coordinates.

    Supports independent X and Y scaling for civil long sections / profiles.
    """
    scale_x: float = 1.0       # e.g., 100.0 for 1:100 scale (1 paper mm = 100 model mm)
    scale_y: float = 1.0       # e.g., 10.0 for 1:10 vertical distortion in profiles
    offset_x: float = 0.0      # Local origin translation (Northing/Easting shift)
    offset_y: float = 0.0
    rotation_rad: float = 0.0  # Rotation in radians

    def apply(self, pt: Point2D) -> Point2D:
        """Transforms a paper point (mm) to real-world model coordinates."""
        import math
        rx = pt.x * math.cos(self.rotation_rad) - pt.y * math.sin(self.rotation_rad)
        ry = pt.x * math.sin(self.rotation_rad) + pt.y * math.cos(self.rotation_rad)
        return Point2D(
            x=(rx * self.scale_x) + self.offset_x,
            y=(ry * self.scale_y) + self.offset_y
        )

    def inverse(self, pt: Point2D) -> Point2D:
        """Transforms real-world model coordinates back to paper coordinates (mm)."""
        import math
        dx = (pt.x - self.offset_x) / self.scale_x
        dy = (pt.y - self.offset_y) / self.scale_y
        cos_r = math.cos(-self.rotation_rad)
        sin_r = math.sin(-self.rotation_rad)
        return Point2D(
            x=dx * cos_r - dy * sin_r,
            y=dx * sin_r + dy * cos_r
        )


class SourceTrace(BaseModel):
    """Traceability link to immutable source document."""
    page_number: int
    source_type: str = "vector_path"  # 'vector_path' or 'raster_bbox'
    pdf_path_index: Optional[int] = None
    bbox_points: Optional[BoundingBox] = None  # In PDF points (72 pt = 1 inch)
    raw_svg_path: Optional[str] = None


# ---------------------------------------------------------------------------
# 1. Sheet Record
# ---------------------------------------------------------------------------
class Sheet(BaseModel):
    """Drawing sheet metadata and envelope."""
    id: UUID = Field(default_factory=uuid4)
    document_id: str
    revision: str = "0"
    page_number: int
    paper_size: str = "A1"  # A0, A1, A2, A3, etc.
    width_pt: float         # Width in PDF points
    height_pt: float        # Height in PDF points
    title_block_info: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# 2. View Record
# ---------------------------------------------------------------------------
class View(BaseModel):
    """Calibrated view envelope on a sheet.
    
    A single civil drawing sheet may mix multiple views with different scales
    (e.g., 1:100 layout plan beside 1:10 reinforcement details, or long sections
    with separate horizontal and vertical scales).
    """
    id: UUID = Field(default_factory=uuid4)
    sheet_id: UUID
    name: str = "View 1"
    view_type: ViewType = ViewType.PLAN
    boundary_on_sheet: BoundingBox  # Bounding rectangle in PDF points
    scale_ratio_x: float = 100.0   # 1:100 means 100.0
    scale_ratio_y: float = 100.0   # Long sections may have e.g. 10.0 (1:10 V / 1:100 H)
    is_not_to_scale: bool = False
    model_units: Unit = Unit.MILLIMETERS
    transform: Transform2D = Field(default_factory=Transform2D)
    datum_elevation: Optional[float] = None
    grid_origin: Optional[Point2D] = None


# ---------------------------------------------------------------------------
# 3. Entity Record
# ---------------------------------------------------------------------------
class Entity(BaseModel):
    """Cleaned 2D vector CAD element in model coordinates."""
    id: UUID = Field(default_factory=uuid4)
    view_id: UUID
    entity_type: EntityType
    layer: str = "0"
    linetype: str = "CONTINUOUS"
    lineweight: float = 0.25  # mm
    color_index: int = 7      # ACI color index (7 = White/Black)
    coordinates: List[Point2D]  # Vertices in model units
    parameters: Dict[str, Any] = Field(default_factory=dict)  # radius, start_angle, end_angle, hatch_pattern
    source_trace: Optional[SourceTrace] = None
    tolerance_model_mm: float = 0.2  # Expected physical tolerance


# ---------------------------------------------------------------------------
# 4. Annotation Record
# ---------------------------------------------------------------------------
class Annotation(BaseModel):
    """Extracted text, dimension, level or callout with source link."""
    id: UUID = Field(default_factory=uuid4)
    view_id: UUID
    kind: AnnotationKind
    raw_text: str
    parsed_value: Optional[float] = None  # Numeric value (e.g. 4000.0 mm)
    unit: Unit = Unit.MILLIMETERS
    text_position: Point2D
    dimension_line_pts: List[Point2D] = Field(default_factory=list)
    linked_entity_ids: List[UUID] = Field(default_factory=list)
    source_trace: Optional[SourceTrace] = None
    confidence_score: float = 1.0


# ---------------------------------------------------------------------------
# 5. Constraint Record
# ---------------------------------------------------------------------------
class Constraint(BaseModel):
    """Geometric and dimensional relation used by the solver."""
    id: UUID = Field(default_factory=uuid4)
    view_id: UUID
    constraint_type: ConstraintType
    entity_ids: List[UUID]
    annotation_id: Optional[UUID] = None
    target_value: Optional[float] = None  # e.g., 4000.0 mm for distance constraint
    weight: float = 1.0                   # Higher weight for verified printed dimensions
    leftover_error: float = 0.0           # Residual error after solving
    is_satisfied: bool = True


# ---------------------------------------------------------------------------
# 6. Review Record
# ---------------------------------------------------------------------------
class Review(BaseModel):
    """Audit trail and human-in-the-loop review state."""
    id: UUID = Field(default_factory=uuid4)
    target_id: UUID                      # Entity ID, Annotation ID, or Constraint ID
    target_type: str                     # 'entity', 'annotation', 'constraint'
    status: ReviewStatus = ReviewStatus.PENDING
    confidence_evidence: Dict[str, Any] = Field(default_factory=dict)
    flag_reason: Optional[str] = None
    reviewer: Optional[str] = None
    reviewed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Complete Drawing Container
# ---------------------------------------------------------------------------
class DrawingModel(BaseModel):
    """Aggregate model representing an entire processed civil drawing."""
    sheet: Sheet
    views: List[View] = Field(default_factory=list)
    entities: List[Entity] = Field(default_factory=list)
    annotations: List[Annotation] = Field(default_factory=list)
    constraints: List[Constraint] = Field(default_factory=list)
    reviews: List[Review] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
