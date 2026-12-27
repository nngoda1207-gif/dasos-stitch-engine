"""Direction preview: scanlines at a given angle, clipped to a region mask.

Used to show where fill or satin rows would run before anything is stitched. The
output is geometry in design millimetres (Y up), so the browser can draw it directly.
"""

from __future__ import annotations

import math

import numpy as np

MAX_SEGMENTS = 4000


def hatch_segments(mask: np.ndarray, angle_deg: float, spacing_mm: float, ppm: float,
                   height_px: int, sample_px: float = 0.5) -> list[list[list[float]]]:
    """mask: bool (rows, cols). Angle is in design coordinates (0 = +x, 90 = +y up).
    Returns [[[x0,y0],[x1,y1]], ...] in mm, Y up, clipped to the mask."""
    if spacing_mm <= 0:
        raise ValueError("spacing must be positive")
    rows, cols = np.nonzero(mask)
    if rows.size == 0:
        return []
    th = math.radians(angle_deg)
    ux, uy = math.cos(th), -math.sin(th)     # direction in image pixel coordinates (x right, y down)
    vx, vy = -uy, ux                         # perpendicular
    px = cols.astype(float)
    py = rows.astype(float)
    along = px * ux + py * uy
    across = px * vx + py * vy
    a0, a1 = along.min(), along.max()
    v0, v1 = across.min(), across.max()
    step_px = spacing_mm * ppm
    segments: list[list[list[float]]] = []
    v = v0 + step_px / 2
    h, w = mask.shape
    while v <= v1 and len(segments) < MAX_SEGMENTS:
        t = np.arange(a0, a1 + sample_px, sample_px)
        x = t * ux + v * vx
        y = t * uy + v * vy
        xi = np.rint(x).astype(int)
        yi = np.rint(y).astype(int)
        ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
        inside = np.zeros(t.shape, dtype=bool)
        inside[ok] = mask[yi[ok], xi[ok]]
        start = None
        for k, flag in enumerate(inside):
            if flag and start is None:
                start = k
            elif not flag and start is not None:
                segments.append(_to_mm(t[start], t[k - 1], v, ux, uy, vx, vy, ppm, height_px))
                start = None
        if start is not None:
            segments.append(_to_mm(t[start], t[-1], v, ux, uy, vx, vy, ppm, height_px))
        v += step_px
    return segments[:MAX_SEGMENTS]


def _to_mm(ta, tb, v, ux, uy, vx, vy, ppm, height_px):
    p0 = (ta * ux + v * vx, ta * uy + v * vy)
    p1 = (tb * ux + v * vx, tb * uy + v * vy)
    return [[p0[0] / ppm, (height_px - 1 - p0[1]) / ppm],
            [p1[0] / ppm, (height_px - 1 - p1[1]) / ppm]]
