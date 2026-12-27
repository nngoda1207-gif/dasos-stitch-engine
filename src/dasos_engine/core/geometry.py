"""Geometry helpers: distances, cubic Bezier flattening, arc-length resampling."""

from __future__ import annotations

import math
from collections.abc import Sequence

Point = tuple[float, float]


def distance(a: Point, b: Point) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def polyline_length(points: Sequence[Point]) -> float:
    return sum(distance(points[i], points[i + 1]) for i in range(len(points) - 1))


def cubic_bezier_points(p0: Point, p1: Point, p2: Point, p3: Point, segments: int = 16) -> list[Point]:
    """Sample a cubic Bezier curve at segments+1 evenly spaced parameters."""
    if segments < 1:
        raise ValueError("segments must be >= 1")
    out: list[Point] = []
    for i in range(segments + 1):
        t = i / segments
        mt = 1.0 - t
        a, b, c, d = mt * mt * mt, 3 * mt * mt * t, 3 * mt * t * t, t * t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def flatten_bezier_path(control_points: Sequence[Point], segments_per_curve: int = 16) -> list[Point]:
    """Flatten a chain of cubic Beziers (3k+1 control points, k >= 1) into a polyline."""
    n = len(control_points)
    if n < 4 or (n - 1) % 3 != 0:
        raise ValueError("a cubic Bezier path needs 3k+1 control points, k >= 1")
    pts: list[Point] = [control_points[0]]
    for i in range(0, n - 1, 3):
        curve = cubic_bezier_points(control_points[i], control_points[i + 1],
                                    control_points[i + 2], control_points[i + 3],
                                    segments_per_curve)
        pts.extend(curve[1:])
    return pts


def resample_polyline(points: Sequence[Point], step: float) -> list[Point]:
    """Points spaced `step` apart along arc length, starting at points[0].

    The final point of the input is always included, so the last stitch may be
    shorter than `step`. Spacing is measured along the path, so corners are
    followed correctly (chords across a corner are shorter than `step`).
    """
    if step <= 0:
        raise ValueError("step must be positive")
    if not points:
        return []
    if len(points) == 1:
        return [points[0]]
    out: list[Point] = [points[0]]
    carried = 0.0  # distance travelled since the last emitted point
    for a, b in zip(points, points[1:]):
        seg = distance(a, b)
        if seg == 0:
            continue
        pos = step - carried
        while pos <= seg:
            t = pos / seg
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            pos += step
        carried = seg - (pos - step)
    end = points[-1]
    if distance(out[-1], end) > 1e-9:
        out.append(end)
    return out


def _point_segment_distance(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    seg2 = dx * dx + dy * dy
    if seg2 == 0:
        return distance(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / seg2))
    return distance(p, (a[0] + t * dx, a[1] + t * dy))


def douglas_peucker(points: Sequence[Point], tolerance: float) -> list[Point]:
    """Simplify a polyline so every dropped point is within `tolerance` of the result."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        s, e = stack.pop()
        if e <= s + 1:
            continue
        best, best_d = s, -1.0
        for i in range(s + 1, e):
            d = _point_segment_distance(points[i], points[s], points[e])
            if d > best_d:
                best, best_d = i, d
        if best_d > tolerance:
            keep[best] = True
            stack.append((s, best))
            stack.append((best, e))
    return [p for p, k in zip(points, keep) if k]


def turn_angle_deg(a: Point, b: Point, c: Point) -> float:
    """Absolute change of direction at b, in degrees (0 = straight)."""
    v1 = (b[0] - a[0], b[1] - a[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    cross = v1[0] * v2[1] - v1[1] * v2[0]
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    return abs(math.degrees(math.atan2(cross, dot)))


def resample_polyline_keep_corners(points: Sequence[Point], step: float, *,
                                   corner_deg: float = 35.0,
                                   simplify_tol: float = 1.0) -> list[Point]:
    """Resample with stitches forced onto sharp corners.

    1. Simplify the path (Douglas-Peucker) so pixel staircases become straight runs.
    2. Mark points whose direction changes by more than `corner_deg` as corners.
    3. Resample each run between corners, so corners are always stitch points.

    Plain arc-length resampling cuts corners: a chord across a 90-degree corner
    loses up to about step/2 of geometry.
    """
    simplified = douglas_peucker(points, simplify_tol)
    if len(simplified) < 3:
        return resample_polyline(simplified, step)
    corners = [i for i in range(1, len(simplified) - 1)
               if turn_angle_deg(simplified[i - 1], simplified[i], simplified[i + 1]) > corner_deg]
    cuts = [0] + corners + [len(simplified) - 1]
    out: list[Point] = []
    for s, e in zip(cuts, cuts[1:]):
        piece = resample_polyline(simplified[s:e + 1], step)
        out.extend(piece if not out else piece[1:])
    return out
