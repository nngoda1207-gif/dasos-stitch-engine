"""Phase 0 vertical slice: line art image -> running-stitch Pattern.

Stages: load mask -> skeleton -> trace -> classify (objects) -> sequence ->
running stitches -> center in hoop -> END marker -> validate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

from dasos_engine.core.constraints import GENERIC_DST, MachineConstraints, Violation, validate_pattern
from dasos_engine.core.geometry import Point, polyline_length
from dasos_engine.core.profiles import FabricProfile, get_profile
from dasos_engine.core.types import Pattern, Stitch, StitchCommand, StitchType
from dasos_engine.core.units import UNITS_PER_MM
from dasos_engine.imaging.loader import load_ink_mask
from dasos_engine.imaging.skeleton import skeletonize_mask, trace_skeleton
from dasos_engine.objects.model import EmbroideryObject
from dasos_engine.sequencing.order import sequence_polylines
from dasos_engine.shapes.classify import recommend_stitch_type
from dasos_engine.stitches.running import running_stitches


@dataclass
class RunningStitchResult:
    pattern: Pattern
    objects: list[EmbroideryObject]
    violations: list[Violation]
    skipped: list[str] = field(default_factory=list)
    # Translation applied to centre the design in the hoop (units). Lets a viewer
    # place the original image under the stitches. Added for the visual preview.
    offset_units: tuple[int, int] = (0, 0)

    @property
    def has_errors(self) -> bool:
        return any(v.severity == "error" for v in self.violations)


def extract_objects(image_path: str | Path, *, target_width_mm: float, threshold: int,
                    min_path_mm: float) -> tuple[list[EmbroideryObject], float]:
    raster = load_ink_mask(image_path, threshold=threshold, target_width_mm=target_width_mm)
    if not raster.mask.any():
        return [], raster.px_per_mm
    ppm = raster.px_per_mm
    height_px = raster.mask.shape[0]
    half_width_px = distance_transform_edt(raster.mask)
    skel = skeletonize_mask(raster.mask)

    objects: list[EmbroideryObject] = []
    for path in trace_skeleton(skel):
        geometry: list[Point] = [(c / ppm, (height_px - 1 - r) / ppm) for r, c in path]
        if polyline_length(geometry) < min_path_mm:
            continue  # stray pixels and specks
        width_mm = float(np.median([2.0 * half_width_px[r, c] for r, c in path])) / ppm
        stype, reason = recommend_stitch_type(width_mm)
        objects.append(EmbroideryObject(
            object_id=f"obj_{len(objects) + 1:03d}",
            geometry=[geometry],
            stitch_type=stype,
            classification_reason=reason,
        ))
    return objects, ppm


def _center_in_hoop(stitches: list[Stitch], hoop_w: int, hoop_h: int) -> tuple[list[Stitch], int, int]:
    if not stitches:
        return stitches, 0, 0
    xs = [s.x for s in stitches]
    ys = [s.y for s in stitches]
    dx = (hoop_w - (max(xs) - min(xs))) // 2 - min(xs)
    dy = (hoop_h - (max(ys) - min(ys))) // 2 - min(ys)
    return [Stitch(s.x + dx, s.y + dy, s.cmd) for s in stitches], dx, dy


def line_art_to_running_pattern(
    image_path: str | Path,
    *,
    profile: FabricProfile | None = None,
    target_width_mm: float = 60.0,
    threshold: int = 128,
    stitch_length_mm: float | None = None,
    min_path_mm: float = 0.5,
    constraints: MachineConstraints = GENERIC_DST,
) -> RunningStitchResult:
    profile = profile or get_profile("cotton_stable")
    stitch_mm = stitch_length_mm if stitch_length_mm is not None else profile.running_stitch_mm
    if not constraints.min_stitch_mm <= stitch_mm <= constraints.max_stitch_mm:
        raise ValueError(f"stitch length {stitch_mm} mm is outside the machine range "
                         f"{constraints.min_stitch_mm}..{constraints.max_stitch_mm} mm")

    objects, ppm = extract_objects(image_path, target_width_mm=target_width_mm,
                                   threshold=threshold, min_path_mm=min_path_mm)
    skipped = [f"{o.object_id}: {o.stitch_type.value} is not implemented yet "
               f"({o.classification_reason})"
               for o in objects if o.stitch_type is not StitchType.RUNNING]

    running_polys = [pl for o in objects if o.stitch_type is StitchType.RUNNING for pl in o.geometry]
    ordered = [pl for _, pl in sequence_polylines(running_polys)]
    stitches = running_stitches(ordered, stitch_mm)

    hoop_w = round(constraints.hoop_width_mm * UNITS_PER_MM)
    hoop_h = round(constraints.hoop_height_mm * UNITS_PER_MM)
    stitches, dx, dy = _center_in_hoop(stitches, hoop_w, hoop_h)
    if stitches:
        last = stitches[-1]
        stitches.append(Stitch(last.x, last.y, StitchCommand.END))

    pattern = Pattern(
        stitches=stitches,
        thread_colors=["#000000"],
        metadata={
            "source": Path(image_path).name,
            "profile": profile.name,
            "stitch_length_mm": stitch_mm,
            "target_width_mm": target_width_mm,
            "px_per_mm": ppm,
            "hoop_mm": [constraints.hoop_width_mm, constraints.hoop_height_mm],
            "machine": constraints.name,
            "generator": "running-stitch/0.1.0",
        },
    )
    violations = validate_pattern(pattern, constraints)
    return RunningStitchResult(pattern=pattern, objects=objects, violations=violations,
                               skipped=skipped, offset_units=(dx, dy))
