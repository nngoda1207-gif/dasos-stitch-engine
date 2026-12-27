"""Core data types shared by every stage of the engine."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum


class StitchCommand(str, Enum):
    """What the machine does at a stitch position.

    NORMAL:       sew from the previous position to this one.
    JUMP:         move to this position with the needle up (no sewing).
    TRIM:         cut the thread at this position (zero-length marker).
    COLOR_CHANGE: stop and change thread at this position.
    END:          end of design.
    """

    NORMAL = "NORMAL"
    JUMP = "JUMP"
    TRIM = "TRIM"
    COLOR_CHANGE = "COLOR_CHANGE"
    END = "END"


class StitchType(str, Enum):
    RUNNING = "running"
    SATIN = "satin"
    FILL = "fill"
    TRIPLE_RUN = "triple_run"
    MANUAL = "manual"


@dataclass(frozen=True, slots=True)
class Stitch:
    x: int
    y: int
    cmd: StitchCommand = StitchCommand.NORMAL


@dataclass
class Pattern:
    """Internal, machine-independent stitch program."""

    stitches: list[Stitch] = field(default_factory=list)
    thread_colors: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def stitch_count(self) -> int:
        return sum(1 for s in self.stitches if s.cmd is StitchCommand.NORMAL)

    def sewn_length_units(self) -> float:
        total = 0.0
        for prev, cur in zip(self.stitches, self.stitches[1:]):
            if cur.cmd is StitchCommand.NORMAL:
                total += math.hypot(cur.x - prev.x, cur.y - prev.y)
        return total
