"""Running-stitch generation: resample a polyline at a fixed stitch length.

Output convention per polyline:
  JUMP at the first point (needle moves there without sewing),
  NORMAL stitches along the path (sharp corners are always stitch points),
  TRIM marker at the last point (cut thread before the next move).
"""

from __future__ import annotations

from dasos_engine.core.geometry import Point, resample_polyline_keep_corners
from dasos_engine.core.types import Stitch, StitchCommand
from dasos_engine.core.units import to_units


def running_stitches(polylines_mm: list[list[Point]], stitch_length_mm: float) -> list[Stitch]:
    if stitch_length_mm <= 0:
        raise ValueError("stitch length must be positive")
    step_units = to_units(stitch_length_mm)
    out: list[Stitch] = []
    for poly in polylines_mm:
        pts = resample_polyline_keep_corners([(to_units(x), to_units(y)) for x, y in poly], step_units)
        ints: list[tuple[int, int]] = []
        for x, y in pts:
            p = (round(x), round(y))
            if not ints or p != ints[-1]:
                ints.append(p)
        if len(ints) < 2:
            continue
        out.append(Stitch(*ints[0], StitchCommand.JUMP))
        out.extend(Stitch(x, y, StitchCommand.NORMAL) for x, y in ints[1:])
        out.append(Stitch(*ints[-1], StitchCommand.TRIM))
    return out
