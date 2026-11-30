"""Civil Annotation Parsing & Classification Engine.

Parses unstructured OCR/PDF text into structured engineering annotations:
- Linear dimensions (e.g. '4000', '4,000', '4.00 m', '250 mm')
- Radial & diameter callouts (e.g. 'R 500', 'DIA 600', 'Ø300')
- Reduced Levels & Datums (e.g. 'RL +102.350', 'FGL 45.20', 'T.O.C. +14.500')
- Gradients & slopes (e.g. '1:100', '1 in 40', '2.5%')
- Chainages (e.g. 'CH 10+250', 'STA 14+000')
- Structural reinforcement callouts (e.g. '4-T16-01-200', 'H12 @ 150 B1')
"""

from __future__ import annotations

import re
from typing import Optional, Tuple
from uuid import UUID
from civil_cad.models.drawing_model import (
    Annotation,
    AnnotationKind,
    Point2D,
    Unit,
)


class CivilAnnotationParser:
    """Regex & heuristics parser for civil drawing callouts."""

    # Patterns
    RE_CHAINAGE = re.compile(r"^(?:CH|STA)[\s.:]*([0-9]+)\+([0-9]{2,3}(?:\.[0-9]+)?)$", re.IGNORECASE)
    RE_REDUCED_LEVEL = re.compile(
        r"^(?:RL|FGL|NGL|T\.O\.C\.|B\.O\.C\.|DATUM)[\s.:]*([+-]?[0-9]+(?:\.[0-9]{1,3})?)\s*(?:M)?$",
        re.IGNORECASE,
    )
    RE_GRADIENT = re.compile(r"^(?:1\s*[:/]\s*([0-9]+(?:\.[0-9]+)?)|([+-]?[0-9]+(?:\.[0-9]+)?)\s*%)$", re.IGNORECASE)
    RE_RADIAL = re.compile(r"^(?:R|RAD|RADIUS)[\s.:]*([0-9]+(?:\.[0-9]+)?)$", re.IGNORECASE)
    RE_DIAMETER = re.compile(r"^(?:DIA|%%C|Ø|\u00D8)[\s.:]*([0-9]+(?:\.[0-9]+)?)$", re.IGNORECASE)
    RE_REBAR = re.compile(r"^([0-9]+)[-\s]*([TYHRB])([0-9]{2})[-\s]*([0-9]{1,3})?[-\s@]*([0-9]{2,4})?", re.IGNORECASE)
    RE_LINEAR_DIM = re.compile(
        r"^([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+(?:\.[0-9]+)?)\s*(MM|M|CM|IN|\")?$",
        re.IGNORECASE,
    )

    @classmethod
    def parse_annotation_text(
        cls,
        text: str,
        view_id: UUID,
        position: Point2D,
    ) -> Annotation:
        """Classifies and extracts numerical parameters from raw text."""
        clean_text = text.strip()

        # 1. Chainage
        m = cls.RE_CHAINAGE.match(clean_text)
        if m:
            km = float(m.group(1))
            m_val = float(m.group(2))
            chainage_meters = km * 1000.0 + m_val
            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.CHAINAGE,
                raw_text=clean_text,
                parsed_value=chainage_meters,
                unit=Unit.METERS,
                text_position=position,
            )

        # 2. Reduced Level / Elevation
        m = cls.RE_REDUCED_LEVEL.match(clean_text)
        if m:
            val = float(m.group(1))
            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.REDUCED_LEVEL,
                raw_text=clean_text,
                parsed_value=val,
                unit=Unit.METERS,
                text_position=position,
            )

        # 3. Gradient / Slope
        m = cls.RE_GRADIENT.match(clean_text)
        if m:
            if m.group(1):  # 1:N
                ratio = 1.0 / float(m.group(1))
            else:  # percentage
                ratio = float(m.group(2)) / 100.0
            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.GRADIENT,
                raw_text=clean_text,
                parsed_value=ratio,
                unit=Unit.MILLIMETERS,
                text_position=position,
            )

        # 4. Radial Dimension
        m = cls.RE_RADIAL.match(clean_text)
        if m:
            val = float(m.group(1))
            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.RADIAL_DIMENSION,
                raw_text=clean_text,
                parsed_value=val,
                unit=Unit.MILLIMETERS,
                text_position=position,
            )

        # 5. Diameter Dimension
        m = cls.RE_DIAMETER.match(clean_text)
        if m:
            val = float(m.group(1))
            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.RADIAL_DIMENSION,
                raw_text=clean_text,
                parsed_value=val / 2.0,  # Store radius as canonical value
                unit=Unit.MILLIMETERS,
                text_position=position,
            )

        # 6. Rebar Callout
        m = cls.RE_REBAR.match(clean_text)
        if m:
            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.REBAR_CALLOUT,
                raw_text=clean_text,
                parsed_value=float(m.group(3)),  # Bar diameter
                unit=Unit.MILLIMETERS,
                text_position=position,
            )

        # 7. Linear Dimension
        m = cls.RE_LINEAR_DIM.match(clean_text)
        if m:
            num_str = m.group(1).replace(",", "")
            val = float(num_str)
            unit_str = m.group(2)
            unit = Unit.MILLIMETERS
            if unit_str:
                u_upper = unit_str.upper()
                if u_upper == "M":
                    unit = Unit.METERS
                    val *= 1000.0  # Canonicalize to mm in civil plans
                elif u_upper == "CM":
                    unit = Unit.CENTIMETERS
                    val *= 10.0
                elif u_upper in ("IN", '"'):
                    unit = Unit.INCHES
                    val *= 25.4
            elif val < 50.0 and "." in num_str:
                # In civil drawings, values < 50.0 with decimal are often meters (e.g. 12.500)
                pass

            return Annotation(
                view_id=view_id,
                kind=AnnotationKind.LINEAR_DIMENSION,
                raw_text=clean_text,
                parsed_value=val,
                unit=Unit.MILLIMETERS,
                text_position=position,
            )

        # Fallback to general note
        return Annotation(
            view_id=view_id,
            kind=AnnotationKind.GENERAL_NOTE,
            raw_text=clean_text,
            parsed_value=None,
            unit=Unit.MILLIMETERS,
            text_position=position,
        )
