"""Developer preview: draw a Pattern as a PNG. Not a simulation (Phase 10 replaces it).

Usage: python tools/preview_pattern.py pattern.json preview.png
NORMAL stitches are black, JUMP moves are light grey, Y is flipped to match the design.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

from dasos_engine.core.serialize import load_pattern
from dasos_engine.core.types import StitchCommand


def render(pattern, out: Path, margin: int = 20) -> None:
    pts = [(s.x, s.y, s.cmd) for s in pattern.stitches]
    if not pts:
        raise ValueError("pattern is empty")
    minx = min(p[0] for p in pts)
    maxx = max(p[0] for p in pts)
    miny = min(p[1] for p in pts)
    maxy = max(p[1] for p in pts)
    img = Image.new("RGB", (maxx - minx + 2 * margin, maxy - miny + 2 * margin), "white")
    d = ImageDraw.Draw(img)

    def px(x, y):
        return (x - minx + margin, maxy - y + margin)

    for (x0, y0, _), (x1, y1, c1) in zip(pts, pts[1:]):
        if c1 is StitchCommand.NORMAL:
            d.line([px(x0, y0), px(x1, y1)], fill="black", width=2)
        elif c1 is StitchCommand.JUMP:
            d.line([px(x0, y0), px(x1, y1)], fill=(190, 190, 190), width=1)
    img.save(out)


if __name__ == "__main__":
    render(load_pattern(Path(sys.argv[1])), Path(sys.argv[2]))
    print(f"wrote {sys.argv[2]}")
