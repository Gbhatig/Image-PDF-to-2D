"""Dimension Solving & Chain Conflict Detection Engine.

Key Requirements:
1. Printed dimensions take precedence via weighted least squares constraint solving.
2. Dimension chain validation: Detect and flag discrepancy between sub-spans and overall spans
   (e.g., 4000 + 4000 + 3950 = 11950 vs 12000 => 50 mm mismatch). NEVER spread silently.
3. Dual-tolerance reporting:
   - Dimension-driven geometry: strict tolerance (<= 1 mm model units).
   - Traced raster/vector geometry: paper tolerance (0.2 mm on paper * view scale).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any
from uuid import UUID
import numpy as np
from scipy.optimize import least_squares

from civil_cad.models.drawing_model import (
    Annotation,
    Constraint,
    ConstraintType,
    Entity,
    Point2D,
    ReviewStatus,
)


@dataclass
class ChainCheckResult:
    """Outcome of a dimensional chain check."""
    chain_name: str
    sub_spans: List[float]
    overall_span: float
    sum_sub_spans: float
    discrepancy: float
    is_valid: bool
    annotation_ids: List[UUID]
    flag_message: Optional[str] = None


class DimensionChainChecker:
    """Verifies that cumulative partial dimensions match overall dimensions along any axis."""

    def __init__(self, tolerance_mm: float = 1.0):
        self.tolerance_mm = tolerance_mm

    def check_linear_chain(
        self,
        chain_name: str,
        sub_spans: List[float],
        overall_span: float,
        annotation_ids: Optional[List[UUID]] = None,
    ) -> ChainCheckResult:
        """Verifies a single dimension chain."""
        sum_subs = sum(sub_spans)
        discrepancy = abs(sum_subs - overall_span)
        is_valid = discrepancy <= self.tolerance_mm

        flag_msg = None
        if not is_valid:
            flag_msg = (
                f"Dimension chain mismatch in '{chain_name}': Sub-spans sum to "
                f"{sum_subs:.2f} mm, but overall dimension reads {overall_span:.2f} mm. "
                f"Unexplained discrepancy of {discrepancy:.2f} mm flagged for human review."
            )

        return ChainCheckResult(
            chain_name=chain_name,
            sub_spans=sub_spans,
            overall_span=overall_span,
            sum_sub_spans=sum_subs,
            discrepancy=discrepancy,
            is_valid=is_valid,
            annotation_ids=annotation_ids or [],
            flag_message=flag_msg,
        )


@dataclass
class SolverResidualReport:
    """Report generated after constraint satisfaction."""
    success: bool
    iterations: int
    cost: float
    residuals: Dict[str, float]
    max_residual: float
    unresolved_constraints: List[Constraint] = field(default_factory=list)


class DimensionConstraintSolver:
    """Solves 2D geometric and dimensional constraints using Weighted Least Squares.

    Moves vertices deterministically to satisfy printed dimensions while preserving
    topological adjacency and orthogonality.
    """

    def __init__(
        self,
        dimension_weight: float = 100.0,
        ortho_weight: float = 10.0,
        position_weight: float = 1.0,
        max_tolerance_mm: float = 1.0,
    ):
        self.dimension_weight = dimension_weight
        self.ortho_weight = ortho_weight
        self.position_weight = position_weight
        self.max_tolerance_mm = max_tolerance_mm

    def solve_1d_axis_positions(
        self,
        initial_coords: np.ndarray,
        distance_targets: List[Tuple[int, int, float, float]],  # (idx_a, idx_b, target_dist, weight)
        fixed_indices: Optional[List[int]] = None,
    ) -> Tuple[np.ndarray, SolverResidualReport]:
        """Solves 1D grid/column/wall positions along a primary axis (e.g., Easting or Northing).

        Args:
            initial_coords: Array of initial positions [x0, x1, x2, ...]
            distance_targets: List of constraints (i, j, target_distance, weight)
            fixed_indices: Indices of points that cannot move (e.g. boundary/datum)

        Returns:
            Tuple of (optimized_coordinates, SolverResidualReport)
        """
        n = len(initial_coords)
        fixed = set(fixed_indices or [0])  # Fix the first point as origin by default

        def objective(x: np.ndarray) -> np.ndarray:
            residuals = []
            # 1. Distance constraints between points
            for i, j, dist_target, weight in distance_targets:
                actual_dist = x[j] - x[i]
                residuals.append(weight * (actual_dist - dist_target))

            # 2. Regularization / minimum movement from original scanned coordinates
            for i in range(n):
                if i not in fixed:
                    residuals.append(self.position_weight * (x[i] - initial_coords[i]))

            # 3. Fixed point constraint
            for f_idx in fixed:
                residuals.append(1000.0 * (x[f_idx] - initial_coords[f_idx]))

            return np.array(residuals, dtype=np.float64)

        result = least_squares(objective, x0=initial_coords, method='lm')
        optimized = result.x

        # Calculate residuals for constraints
        residual_dict = {}
        unresolved = []
        max_res = 0.0

        for idx, (i, j, dist_target, _) in enumerate(distance_targets):
            actual_dist = optimized[j] - optimized[i]
            error = abs(actual_dist - dist_target)
            key = f"dist_{i}_{j}"
            residual_dict[key] = error
            max_res = max(max_res, error)

        report = SolverResidualReport(
            success=result.success,
            iterations=result.nfev,
            cost=result.cost,
            residuals=residual_dict,
            max_residual=max_res,
        )
        return optimized, report
