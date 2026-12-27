"""Skeletonization and skeleton tracing.

Tracing walks 8-connected skeleton pixels into polylines. Every skeleton pixel
belongs to exactly one path. Closed loops are returned with the first pixel
repeated at the end. Junctions are handled greedily (the first unvisited
neighbour is followed), which is adequate for Phase 0 and will be replaced by
proper branch splitting.
"""

from __future__ import annotations

import numpy as np
from skimage.morphology import skeletonize

# 4-connected neighbours first: diagonal steps at corners would skip pixels.
_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))


def skeletonize_mask(mask: np.ndarray) -> np.ndarray:
    return np.asarray(skeletonize(mask), dtype=bool)


def trace_skeleton(skel: np.ndarray) -> list[list[tuple[int, int]]]:
    """Return paths of (row, col) pixels covering every skeleton pixel once."""
    h, w = skel.shape
    visited = np.zeros((h, w), dtype=bool)

    def neighbours(r: int, c: int):
        for dr, dc in _OFFSETS:
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and skel[rr, cc]:
                yield rr, cc

    def walk(r: int, c: int) -> list[tuple[int, int]]:
        """Follow unvisited pixels from (r, c). Returns new pixels, excluding (r, c)."""
        out: list[tuple[int, int]] = []
        while True:
            nxt = None
            for rr, cc in neighbours(r, c):
                if not visited[rr, cc]:
                    nxt = (rr, cc)
                    break
            if nxt is None:
                return out
            visited[nxt] = True
            out.append(nxt)
            r, c = nxt

    def chain_through(r: int, c: int) -> list[tuple[int, int]]:
        forward = walk(r, c)
        backward = walk(r, c)
        return list(reversed(backward)) + [(r, c)] + forward

    def close_if_ring(path: list[tuple[int, int]]) -> list[tuple[int, int]]:
        if len(path) > 2:
            (r0, c0), (r1, c1) = path[0], path[-1]
            if max(abs(r0 - r1), abs(c0 - c1)) == 1:
                path.append(path[0])
        return path

    coords = [(int(r), int(c)) for r, c in zip(*np.nonzero(skel))]
    endpoints = [(r, c) for r, c in coords if sum(1 for _ in neighbours(r, c)) == 1]

    paths: list[list[tuple[int, int]]] = []
    for r, c in endpoints + coords:
        if visited[r, c]:
            continue
        visited[r, c] = True
        paths.append(close_if_ring(chain_through(r, c)))
    return paths
