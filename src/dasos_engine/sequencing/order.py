"""Stitch sequencing: order polylines to reduce travel.

Greedy nearest-neighbour over polyline ends, allowing each polyline to be
sewn in either direction. Heuristic only; O(n^2) is fine at Phase 0 sizes.
"""

from __future__ import annotations

from dasos_engine.core.geometry import Point, distance


def sequence_polylines(polylines: list[list[Point]],
                       start: Point = (0.0, 0.0)) -> list[tuple[int, list[Point]]]:
    remaining = set(range(len(polylines)))
    pen = start
    ordered: list[tuple[int, list[Point]]] = []
    while remaining:
        best: tuple[float, int, bool] | None = None
        for idx in sorted(remaining):
            pl = polylines[idx]
            for reverse in (False, True):
                entry = pl[-1] if reverse else pl[0]
                d = distance(pen, entry)
                if best is None or d < best[0]:
                    best = (d, idx, reverse)
        _, idx, reverse = best
        remaining.remove(idx)
        pl = list(reversed(polylines[idx])) if reverse else list(polylines[idx])
        ordered.append((idx, pl))
        pen = pl[-1]
    return ordered
