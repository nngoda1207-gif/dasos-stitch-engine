"""Coordinate and unit conventions for the whole engine.

* Object geometry (EmbroideryObject) is float millimetres, Y axis UP.
* Stitch coordinates (Pattern) are integers in 0.1 mm "units", Y axis UP,
  origin at the hoop's bottom-left corner.
* Raster images have row 0 at the top. The imaging layer flips Y exactly once.
"""

from __future__ import annotations

UNITS_PER_MM = 10


def to_units(mm: float) -> float:
    """Millimetres to float units. For intermediate geometry only."""
    return mm * UNITS_PER_MM


def mm_to_units(mm: float) -> int:
    """Millimetres to integer stitch units (round half to even)."""
    return round(mm * UNITS_PER_MM)


def units_to_mm(units: float) -> float:
    return units / UNITS_PER_MM
