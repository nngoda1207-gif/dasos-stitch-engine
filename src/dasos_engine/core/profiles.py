"""Configurable fabric profiles.

The values below are STARTING ESTIMATES for planning and testing. They are not
universal settings: each garment and thread must be confirmed on a test swatch.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

CATEGORIES = ("stable", "stretch")
UNDERLAYS = ("none", "center_run", "edge_run", "zigzag")


@dataclass(frozen=True)
class FabricProfile:
    name: str
    category: str
    running_stitch_mm: float
    fill_row_spacing_mm: float
    pull_compensation_mm: float
    underlay: str
    stabilizer: str
    notes: str = ""

    def __post_init__(self) -> None:
        if self.category not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}, got {self.category!r}")
        if self.underlay not in UNDERLAYS:
            raise ValueError(f"underlay must be one of {UNDERLAYS}, got {self.underlay!r}")
        if self.running_stitch_mm <= 0 or self.fill_row_spacing_mm <= 0:
            raise ValueError("stitch length and row spacing must be positive")
        if self.pull_compensation_mm < 0:
            raise ValueError("pull compensation cannot be negative")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "FabricProfile":
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"unknown profile keys: {sorted(unknown)}")
        return cls(**data)


BUILTIN_PROFILES: dict[str, FabricProfile] = {
    p.name: p
    for p in (
        FabricProfile(
            name="cotton_stable",
            category="stable",
            running_stitch_mm=2.5,
            fill_row_spacing_mm=0.4,
            pull_compensation_mm=0.2,
            underlay="center_run",
            stabilizer="cut-away or tear-away, matched to fabric weight",
            notes="Starting estimate for woven cotton. Confirm on a test swatch.",
        ),
        FabricProfile(
            name="hoodie_fleece_stretch",
            category="stretch",
            running_stitch_mm=3.0,
            fill_row_spacing_mm=0.45,
            pull_compensation_mm=0.3,
            underlay="edge_run",
            stabilizer="cut-away mesh; avoid tear-away on knit fleece",
            notes="Starting estimate for hoodie fleece and sweatshirt knits. Stretch "
                  "distorts fine detail, so use longer stitches and heavier underlay. "
                  "Tune on the actual garment.",
        ),
    )
}


def get_profile(name: str) -> FabricProfile:
    try:
        return BUILTIN_PROFILES[name]
    except KeyError:
        raise KeyError(f"unknown profile {name!r}; available: {sorted(BUILTIN_PROFILES)}") from None


def load_profile_file(path: str | Path) -> FabricProfile:
    return FabricProfile.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
