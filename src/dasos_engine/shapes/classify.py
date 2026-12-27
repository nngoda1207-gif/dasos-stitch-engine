"""Automatic stitch-type classification.

This stage only RECOMMENDS a stitch type from measured geometry. It does not
generate stitches. The user can override any recommendation in the object editor.
"""

from __future__ import annotations

from dasos_engine.core.types import StitchType

SATIN_MIN_WIDTH_MM = 1.2
SATIN_MAX_WIDTH_MM = 7.0


def recommend_stitch_type(width_mm: float | None) -> tuple[StitchType, str]:
    if width_mm is None:
        return StitchType.RUNNING, "no width measured; centerline running stitch"
    if width_mm <= 0:
        raise ValueError("width must be positive")
    if width_mm < SATIN_MIN_WIDTH_MM:
        return StitchType.RUNNING, (f"width {width_mm:.2f} mm is below the satin minimum "
                                    f"{SATIN_MIN_WIDTH_MM} mm")
    if width_mm <= SATIN_MAX_WIDTH_MM:
        return StitchType.SATIN, f"width {width_mm:.2f} mm is within the satin range"
    return StitchType.FILL, (f"width {width_mm:.2f} mm exceeds the satin maximum "
                             f"{SATIN_MAX_WIDTH_MM} mm; fill recommended")
