"""Region extraction, measurement, stitch-type recommendation, density and estimates.

Every number here is computed from pixels. The rules are deliberately simple and written
out so they can be read, tested and changed. They are recommendations for a person to
review, not a substitute for digitizing judgement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize

from dasos_engine.analysis.palette import delta_e, rgb_to_hex, srgb_to_lab

# Thresholds (mm unless noted). See docs/phase2_plan.md.
MIN_REGION_MM2 = 0.3
SATIN_MIN_MM = 1.2
SATIN_MAX_MM = 7.0
ELONGATED_RATIO = 2.0
FILL_MIN_AREA_MM2 = 4.0
LONG_COLUMN_MM = 15.0
GRADIENT_L_RANGE = 12.0      # L* spread inside a region that counts as a gradient
FINE_DETAIL_STRETCH_MM = 1.5
MAX_REGIONS = 80

# Density defaults per fabric category (cotton = stable, stretch = knit/fleece).
DENSITY = {
    "stable": {"satin_row_mm": 0.40, "fill_row_mm": 0.40, "fill_stitch_mm": 3.0,
               "zigzag_stitch_mm": 1.0, "underlay_stitch_mm": 2.5},
    "stretch": {"satin_row_mm": 0.45, "fill_row_mm": 0.45, "fill_stitch_mm": 3.5,
                "zigzag_stitch_mm": 1.2, "underlay_stitch_mm": 3.0},
}


@dataclass
class RegionMeasure:
    area_px: int
    area_mm2: float
    width_mm: float
    length_mm: float
    elongation: float
    angle_deg: float            # major-axis direction, design coords
    bbox_mm: tuple[float, float, float, float]
    centroid_mm: tuple[float, float]
    touches_border: bool
    lightness_range: float
    mean_rgb: tuple[float, float, float]
    mean_lab: tuple[float, float, float]
    mean_delta_e_to_thread: float = 0.0


def measure(mask: np.ndarray, ppm: float, height_px: int, rgb: np.ndarray, lab: np.ndarray) -> RegionMeasure:
    rows, cols = np.nonzero(mask)
    area_px = int(rows.size)
    area_mm2 = area_px / (ppm * ppm)
    border = bool(rows.min() == 0 or cols.min() == 0 or rows.max() == mask.shape[0] - 1
                  or cols.max() == mask.shape[1] - 1)

    # Width from the medial axis: 2 x distance-to-edge on the skeleton.
    dt = ndimage.distance_transform_edt(mask)
    skel = skeletonize(mask)
    sk_count = int(np.count_nonzero(skel))
    if sk_count:
        width_px = 2.0 * float(np.median(dt[skel]))
    else:
        width_px = 2.0 * float(dt.max())
    width_mm = max(width_px / ppm, 1.0 / ppm)
    length_mm = max(sk_count / ppm, width_mm)

    # Principal axis from second moments; elongation = sqrt(lambda_max / lambda_min).
    x = cols.astype(float)
    y = rows.astype(float)
    cx, cy = x.mean(), y.mean()
    dx, dy = x - cx, y - cy
    mu20, mu02, mu11 = np.mean(dx * dx), np.mean(dy * dy), np.mean(dx * dy)
    evals = np.linalg.eigvalsh(np.array([[mu20, mu11], [mu11, mu02]]))
    elong = math.sqrt(max(evals[1], 1e-9) / max(evals[0], 1e-9))
    theta_img = 0.5 * math.atan2(2 * mu11, mu20 - mu02)
    angle = -math.degrees(theta_img)            # image y is down; design y is up
    angle = (angle + 90) % 180 - 90            # normalise to (-90, 90]

    pix_lab = lab[rows, cols]
    pix_rgb = rgb[rows, cols]
    l_vals = pix_lab[:, 0]
    l_range = float(np.percentile(l_vals, 95) - np.percentile(l_vals, 5))

    h = height_px
    bbox = (cols.min() / ppm, (h - 1 - rows.max()) / ppm, cols.max() / ppm, (h - 1 - rows.min()) / ppm)
    centroid = (cx / ppm, (h - 1 - cy) / ppm)
    mean_lab = pix_lab.mean(axis=0)
    mean_rgb = pix_rgb.mean(axis=0)
    return RegionMeasure(
        area_px=area_px, area_mm2=area_mm2, width_mm=width_mm, length_mm=length_mm,
        elongation=elong, angle_deg=angle, bbox_mm=tuple(float(v) for v in bbox),
        centroid_mm=tuple(float(v) for v in centroid), touches_border=border,
        lightness_range=l_range,
        mean_rgb=tuple(float(v) for v in mean_rgb),
        mean_lab=tuple(float(v) for v in mean_lab),
    )


def recommend(m: RegionMeasure, fabric: str, ) -> dict:
    """Stitch-type recommendation with the reason written out. Order of rules matters."""
    flags: list[str] = []
    w, a, e, length = m.width_mm, m.area_mm2, m.elongation, m.length_mm
    stretch = fabric == "stretch"
    if w < SATIN_MIN_MM:
        st = "running"
        reason = f"fine line {w:.2f} mm wide is narrower than the satin minimum {SATIN_MIN_MM} mm"
    elif w <= SATIN_MAX_MM and e >= ELONGATED_RATIO:
        if stretch and w <= 3.0:
            st = "zigzag"
            reason = f"narrow elongated column {w:.1f} mm on a stretch fabric; zigzag holds its shape better than satin"
        elif stretch and w >= 4.0 and length >= LONG_COLUMN_MM:
            st = "bean"
            reason = f"long column {length:.0f} mm on a stretch fabric; bean stitch adds strength"
        else:
            st = "satin"
            reason = f"elongated band {w:.1f} mm wide (ratio {e:.1f}) suits satin"
    elif a >= FILL_MIN_AREA_MM2:
        st = "fill"
        reason = f"area {a:.0f} mm2 is too wide for satin; fill covers it"
    else:
        st = "satin"
        reason = f"small compact shape {a:.1f} mm2; satin sews small shapes cleanly"
    if m.lightness_range >= GRADIENT_L_RANGE and st in ("fill", "satin"):
        flags.append("gradient")
        reason += "; shading varies across the region, so a single thread cannot show it"
    if stretch and w < FINE_DETAIL_STRETCH_MM:
        flags.append("fine_detail_on_stretch")
    return {"stitch_type": st, "reason": reason, "flags": flags}


def underlay_for(stitch_type: str, area_mm2: float, fabric: str) -> dict:
    if stitch_type == "running" or area_mm2 < 2.0:
        return {"required": False, "type": "none", "reason": "no underlay needed"}
    if stitch_type == "satin":
        t = "edge_run" if fabric == "stretch" else "center_run"
        reason = "satin columns need a centre run underlay to support the top stitches"
    elif stitch_type == "fill":
        t = "edge_run"
        reason = "fill needs an edge run underlay so its outline does not sink into the fabric"
    else:
        t = "edge_run"
        reason = f"{stitch_type} needs an edge run underlay for stability"
    if fabric == "stretch":
        reason += "; stretch fabric also gets a zigzag underlay layer"
    return {"required": True, "type": t, "reason": reason}


def density_and_count(stitch_type: str, m: RegionMeasure, fabric: str,
                      running_mm: float = 2.5) -> tuple[dict, int]:
    d = DENSITY[fabric]
    L = m.length_mm
    if stitch_type == "running":
        step = running_mm
        count = L / step
        dens = {"kind": "stitch_length", "value_mm": step, "label": f"stitch length {step} mm"}
    elif stitch_type == "satin":
        row = d["satin_row_mm"]
        count = 2 * L / row
        dens = {"kind": "row_spacing", "value_mm": row, "label": f"row spacing {row} mm, two needles per row"}
    elif stitch_type == "bean":
        row = d["satin_row_mm"]
        count = 3 * L / row
        dens = {"kind": "row_spacing", "value_mm": row, "label": f"row spacing {row} mm, bean pattern (3 passes)"}
    elif stitch_type == "zigzag":
        step = d["zigzag_stitch_mm"]
        count = 2 * L / step
        dens = {"kind": "stitch_length", "value_mm": step, "label": f"zigzag {step} mm"}
    elif stitch_type == "fill":
        row, st = d["fill_row_mm"], d["fill_stitch_mm"]
        count = m.area_mm2 / (row * st)
        dens = {"kind": "row_and_stitch", "row_spacing_mm": row, "stitch_mm": st,
                "stitches_per_cm2": round(100 / (row * st)),
                "label": f"rows {row} mm apart, stitches {st} mm, about {round(100 / (row * st))} per cm2"}
    else:
        count, dens = 0.0, {"kind": "none", "label": "not applicable"}
    return dens, int(round(count))
