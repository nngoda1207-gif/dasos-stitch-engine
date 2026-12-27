"""EmbroideryObject: the unit the user edits.

Geometry is float millimetres, Y up. A parameter left as None means "use the
fabric profile default", so editing one object never copies profile values.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from dasos_engine.core.geometry import Point
from dasos_engine.core.types import StitchType


@dataclass
class EmbroideryObject:
    object_id: str
    geometry: list[list[Point]]
    stitch_type: StitchType = StitchType.RUNNING
    color_index: int = 0
    stitch_length_mm: float | None = None
    row_spacing_mm: float | None = None
    angle_deg: float | None = None
    compensation_mm: float | None = None
    underlay: str | None = None
    classification_reason: str = ""

    def with_changes(self, **changes) -> "EmbroideryObject":
        """Return an edited copy; the original is left unchanged."""
        return replace(self, **changes)
