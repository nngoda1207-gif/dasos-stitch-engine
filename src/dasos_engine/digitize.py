"""Approved AI-digitizing decisions -> engine Pattern.

Only regions whose approved stitch type is implemented are sewn. Today that means running
stitch. Other types are reported as "not_implemented" and produce no stitches. Regions are
grouped by thread; a COLOR_CHANGE command separates the groups in sewing order.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from skimage.morphology import skeletonize

from dasos_engine.analysis.analyzer import AnalysisSession
from dasos_engine.analysis.schema import IMPLEMENTED_TYPES, RECOMMENDABLE_TYPES
from dasos_engine.core.constraints import GENERIC_DST, MachineConstraints, Violation, validate_pattern
from dasos_engine.core.geometry import Point, polyline_length
from dasos_engine.core.types import Pattern, Stitch, StitchCommand
from dasos_engine.core.units import UNITS_PER_MM
from dasos_engine.imaging.skeleton import trace_skeleton
from dasos_engine.sequencing.order import sequence_polylines
from dasos_engine.stitches.running import running_stitches

MIN_PATH_MM = 0.5
GENERATOR = "digitize/0.2.0"


class DecisionError(ValueError):
    pass


@dataclass
class RegionDecision:
    region_id: str
    enabled: bool = True
    thread_index: int | None = None
    stitch_type: str | None = None
    angle_deg: float | None = None
    stitch_length_mm: float | None = None


@dataclass
class DigitizeResult:
    pattern: Pattern
    per_region: list[dict]
    violations: list[Violation]
    offset_units: tuple[int, int]

    @property
    def has_errors(self) -> bool:
        return any(v.severity == "error" for v in self.violations)


def parse_decisions(raw: object, session: AnalysisSession) -> dict[str, RegionDecision]:
    known = {r.rid for r in session.regions}
    palette_n = len(session.options.palette)
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise DecisionError("decisions must be a list")
    out: dict[str, RegionDecision] = {}
    for item in raw:
        if not isinstance(item, dict) or item.get("region_id") not in known:
            raise DecisionError("each decision needs a known region_id")
        rid = item["region_id"]
        d = RegionDecision(region_id=rid)
        if "enabled" in item:
            if not isinstance(item["enabled"], bool):
                raise DecisionError("enabled must be true or false")
            d.enabled = item["enabled"]
        if item.get("thread_index") is not None:
            ti = item["thread_index"]
            if isinstance(ti, bool) or not isinstance(ti, int) or not 0 <= ti < palette_n:
                raise DecisionError(f"thread_index must be 0..{palette_n - 1}")
            d.thread_index = ti
        if item.get("stitch_type") is not None:
            if item["stitch_type"] not in RECOMMENDABLE_TYPES:
                raise DecisionError(f"stitch_type must be one of {RECOMMENDABLE_TYPES}")
            d.stitch_type = item["stitch_type"]
        if item.get("angle_deg") is not None:
            a = item["angle_deg"]
            if isinstance(a, bool) or not isinstance(a, (int, float)) or not -180 <= a <= 180:
                raise DecisionError("angle_deg must be between -180 and 180")
            d.angle_deg = float(a)
        if item.get("stitch_length_mm") is not None:
            sl = item["stitch_length_mm"]
            if isinstance(sl, bool) or not isinstance(sl, (int, float)) or not 0.2 <= sl <= 12.1:
                raise DecisionError("stitch_length_mm must be between 0.2 and 12.1")
            d.stitch_length_mm = float(sl)
        if rid in out:
            raise DecisionError(f"duplicate decision for {rid}")
        out[rid] = d
    return out


def build_pattern(session: AnalysisSession, decisions: dict[str, RegionDecision] | None = None,
                  *, constraints: MachineConstraints = GENERIC_DST) -> DigitizeResult:
    decisions = decisions or {}
    ppm, H = session.ppm, session.height_px
    palette = session.options.palette
    default_len = session.options.profile.running_stitch_mm
    # thread index -> list of (region id, stitch length mm, polyline mm)
    groups: dict[int, list[tuple[str, float, list[Point]]]] = {}
    per_region: list[dict] = []

    for r in session.regions:
        d = decisions.get(r.rid, RegionDecision(region_id=r.rid))
        stype = d.stitch_type or r.rec["stitch_type"]
        thread = d.thread_index if d.thread_index is not None else r.thread_index
        entry = {"id": r.rid, "name": r.name, "stitch_type": stype, "thread_index": thread,
                 "thread_hex": palette.threads[thread].hex, "angle_deg": d.angle_deg, "stitches": 0}
        if not d.enabled:
            entry.update(status="disabled", detail="turned off in the design")
        elif stype not in IMPLEMENTED_TYPES:
            entry.update(status="not_implemented",
                         detail=f"{stype} stitching is not implemented yet; region not sewn")
        else:
            step = d.stitch_length_mm or default_len
            mask = session.comp == r.comp_id
            polys: list[list[Point]] = []
            for path in trace_skeleton(skeletonize(mask)):
                pts = [(c / ppm, (H - 1 - row) / ppm) for row, c in path]
                if polyline_length(pts) >= MIN_PATH_MM:
                    polys.append(pts)
            groups.setdefault(thread, []).extend((r.rid, step, pl) for pl in polys)
            if polys:
                entry.update(status="sewn", detail=f"running stitch, {len(polys)} path(s)")
            else:
                entry.update(status="no_paths",
                             detail=f"running stitch found no path of at least {MIN_PATH_MM} mm in this region")
        per_region.append(entry)

    stitches: list[Stitch] = []
    thread_colors: list[str] = []
    counts: dict[str, int] = {}
    for thread in sorted(groups):
        items = groups[thread]
        order = sequence_polylines([pl for _, _, pl in items])
        group_stitches: list[Stitch] = []
        for idx, pl in order:
            rid, step, _ = items[idx]
            run = running_stitches([pl], step)
            counts[rid] = counts.get(rid, 0) + sum(1 for s in run if s.cmd is StitchCommand.NORMAL)
            group_stitches.extend(run)
        if not group_stitches:
            continue
        if stitches:
            last = stitches[-1]
            stitches.append(Stitch(last.x, last.y, StitchCommand.COLOR_CHANGE))
        stitches.extend(group_stitches)
        thread_colors.append(palette.threads[thread].hex)

    for e in per_region:
        e["stitches"] = counts.get(e["id"], 0)

    hoop_w = round(constraints.hoop_width_mm * UNITS_PER_MM)
    hoop_h = round(constraints.hoop_height_mm * UNITS_PER_MM)
    offset = (0, 0)
    real = [s for s in stitches if s.cmd is not StitchCommand.COLOR_CHANGE]
    if real:
        xs = [s.x for s in real]
        ys = [s.y for s in real]
        dx = (hoop_w - (max(xs) - min(xs))) // 2 - min(xs)
        dy = (hoop_h - (max(ys) - min(ys))) // 2 - min(ys)
        stitches = [Stitch(s.x + dx, s.y + dy, s.cmd) for s in stitches]
        offset = (dx, dy)
        stitches.append(Stitch(stitches[-1].x, stitches[-1].y, StitchCommand.END))

    pattern = Pattern(
        stitches=stitches,
        thread_colors=thread_colors,
        metadata={
            "source": session.filename,
            "generator": GENERATOR,
            "analysis_id": session.analysis_id,
            "fabric": session.options.profile.name,
            "hoop_mm": [constraints.hoop_width_mm, constraints.hoop_height_mm],
            "machine": constraints.name,
            "px_per_mm": ppm,
            "stitch_types_generated": sorted({e["stitch_type"] for e in per_region if e["status"] == "sewn"}),
            "not_generated": sorted({e["id"] for e in per_region if e["status"] == "not_implemented"}),
        },
    )
    violations = validate_pattern(pattern, constraints)
    return DigitizeResult(pattern=pattern, per_region=per_region, violations=violations, offset_units=offset)
