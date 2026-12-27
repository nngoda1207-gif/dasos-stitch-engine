"""Machine constraint validation.

Limits here are a generic DST-style profile. Check every value against the
target machine's manual before production use.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from dasos_engine.core.types import Pattern, StitchCommand
from dasos_engine.core.units import UNITS_PER_MM


@dataclass(frozen=True)
class MachineConstraints:
    name: str
    hoop_width_mm: float
    hoop_height_mm: float
    max_stitch_mm: float
    min_stitch_mm: float
    max_jump_mm: float
    max_stitches: int

    def __post_init__(self) -> None:
        if min(self.hoop_width_mm, self.hoop_height_mm, self.max_stitch_mm) <= 0:
            raise ValueError("hoop size and max stitch must be positive")
        if not 0 < self.min_stitch_mm < self.max_stitch_mm:
            raise ValueError("require 0 < min_stitch_mm < max_stitch_mm")


GENERIC_DST = MachineConstraints(
    name="generic_dst",
    hoop_width_mm=100.0,
    hoop_height_mm=100.0,
    max_stitch_mm=12.1,
    min_stitch_mm=0.2,
    max_jump_mm=12.1,
    max_stitches=200_000,
)


@dataclass(frozen=True)
class Violation:
    severity: str  # "error" blocks export, "warning" is reported only
    code: str
    message: str


def validate_pattern(pattern: Pattern, c: MachineConstraints) -> list[Violation]:
    out: list[Violation] = []
    hoop_w = round(c.hoop_width_mm * UNITS_PER_MM)
    hoop_h = round(c.hoop_height_mm * UNITS_PER_MM)

    sewn = pattern.stitch_count()
    if sewn > c.max_stitches:
        out.append(Violation("error", "STITCH_COUNT",
                             f"{sewn} stitches exceeds the limit of {c.max_stitches}"))

    outside = sum(1 for s in pattern.stitches
                  if not (0 <= s.x <= hoop_w and 0 <= s.y <= hoop_h))
    if outside:
        out.append(Violation("error", "OUTSIDE_HOOP",
                             f"{outside} position(s) outside the {c.hoop_width_mm:g} x "
                             f"{c.hoop_height_mm:g} mm hoop"))

    too_long, too_short, long_jumps = 0, 0, 0
    worst_stitch, worst_jump = 0.0, 0.0
    for prev, cur in zip(pattern.stitches, pattern.stitches[1:]):
        d = math.hypot(cur.x - prev.x, cur.y - prev.y) / UNITS_PER_MM
        if d == 0:
            continue
        if cur.cmd is StitchCommand.NORMAL:
            if d > c.max_stitch_mm + 1e-9:
                too_long += 1
                worst_stitch = max(worst_stitch, d)
            elif d < c.min_stitch_mm:
                too_short += 1
        elif cur.cmd is StitchCommand.JUMP and d > c.max_jump_mm:
            long_jumps += 1
            worst_jump = max(worst_jump, d)

    if too_long:
        out.append(Violation("error", "STITCH_TOO_LONG",
                             f"{too_long} stitch(es) longer than {c.max_stitch_mm} mm "
                             f"(worst {worst_stitch:.2f} mm)"))
    if too_short:
        out.append(Violation("warning", "STITCH_TOO_SHORT",
                             f"{too_short} stitch(es) shorter than {c.min_stitch_mm} mm"))
    if long_jumps:
        out.append(Violation("warning", "JUMP_SPLIT_REQUIRED",
                             f"{long_jumps} jump(s) longer than {c.max_jump_mm} mm "
                             f"(worst {worst_jump:.2f} mm); the exporter must split them"))
    return out
