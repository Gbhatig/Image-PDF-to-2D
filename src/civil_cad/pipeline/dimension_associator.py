"""Entity-Annotation Associator & Constraint Graph Generator.

Links dimension annotations to corresponding geometric entities:
1. Finds nearest parallel geometry to dimension extension points.
2. Identifies dimension chains along axes.
3. Validates dimension chains (sub-spans vs overall span).
4. Generates Constraint records for the numerical solver.
"""

from __future__ import annotations

import math
from typing import List, Dict, Tuple, Optional
from uuid import UUID

from civil_cad.models.drawing_model import (
    Entity,
    Annotation,
    AnnotationKind,
    Constraint,
    ConstraintType,
    Point2D,
    Review,
    ReviewStatus,
)
from civil_cad.pipeline.dimension_solver import DimensionChainChecker, ChainCheckResult


class DimensionAssociator:
    """Associates annotations with entities and constructs the constraint graph."""

    def __init__(self, search_radius_mm: float = 300.0, chain_tolerance_mm: float = 1.0):
        self.search_radius_mm = search_radius_mm
        self.chain_checker = DimensionChainChecker(tolerance_mm=chain_tolerance_mm)

    def associate_dimensions_with_entities(
        self,
        view_id: UUID,
        annotations: List[Annotation],
        entities: List[Entity],
    ) -> Tuple[List[Constraint], List[Review], List[ChainCheckResult]]:
        """Associates linear dimensions with entities and generates constraints and audit reviews.

        Returns:
            Tuple of (generated_constraints, audit_reviews, chain_results)
        """
        constraints: List[Constraint] = []
        reviews: List[Review] = []
        chain_results: List[ChainCheckResult] = []

        dim_annotations = [
            a for a in annotations
            if a.kind == AnnotationKind.LINEAR_DIMENSION and a.parsed_value is not None
        ]

        # 1. Generate constraints for each dimension
        for anno in dim_annotations:
            # Find closest entities to dimension line points (if any)
            matched_entity_ids: List[UUID] = []
            if len(anno.dimension_line_pts) >= 2:
                p1, p2 = anno.dimension_line_pts[0], anno.dimension_line_pts[1]
                for ent in entities:
                    for pt in ent.coordinates:
                        if math.hypot(pt.x - p1.x, pt.y - p1.y) <= self.search_radius_mm or \
                           math.hypot(pt.x - p2.x, pt.y - p2.y) <= self.search_radius_mm:
                            if ent.id not in matched_entity_ids:
                                matched_entity_ids.append(ent.id)

            anno.linked_entity_ids = matched_entity_ids

            constraint = Constraint(
                view_id=view_id,
                constraint_type=ConstraintType.DIMENSION_TARGET,
                entity_ids=matched_entity_ids,
                annotation_id=anno.id,
                target_value=anno.parsed_value,
                weight=100.0,  # High precedence for verified printed dimensions
                leftover_error=0.0,
                is_satisfied=True,
            )
            constraints.append(constraint)

        # 2. Check for dimension chains
        # Group dimensions by approximate orientation (horizontal vs vertical)
        horiz_dims = [
            a for a in dim_annotations
            if len(a.dimension_line_pts) >= 2 and abs(a.dimension_line_pts[1].y - a.dimension_line_pts[0].y) < 10.0
        ]

        if len(horiz_dims) >= 2:
            # Check if there is an overall dimension that covers the sub-dimensions
            # Sort by X position
            horiz_dims.sort(key=lambda a: a.dimension_line_pts[0].x)
            # Example heuristic check for sub-spans vs overall span
            total_sub_spans = [a.parsed_value for a in horiz_dims if a.parsed_value]
            # If the largest dimension is approximately the sum of the others
            max_val = max(total_sub_spans)
            subs = [v for v in total_sub_spans if v != max_val]
            if subs:
                res = self.chain_checker.check_linear_chain(
                    chain_name="Horizontal Grid Chain",
                    sub_spans=subs,
                    overall_span=max_val,
                    annotation_ids=[a.id for a in horiz_dims],
                )
                chain_results.append(res)
                if not res.is_valid:
                    reviews.append(
                        Review(
                            target_id=horiz_dims[0].id,
                            target_type="annotation",
                            status=ReviewStatus.FLAGGED,
                            flag_reason=res.flag_message,
                            confidence_evidence={
                                "sub_spans": res.sub_spans,
                                "overall_span": res.overall_span,
                                "discrepancy_mm": res.discrepancy,
                            },
                        )
                    )

        return constraints, reviews, chain_results
