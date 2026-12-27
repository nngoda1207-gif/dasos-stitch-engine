"""Writes samples/color_art.png (400 x 300 px, shown at 80 mm wide = 0.2 mm per px).

Known ground truth, used by the Phase 2 tests:
  * flat red disc (about 140 x 140 px) on white
  * leaf-shaped ellipse with a horizontal gradient from dark green to light green
  * flat yellow disc (about 44 px across)
  * thin black rectangle outline, 4 px wide (0.8 mm)
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def draw(path: Path) -> None:
    W, H = 400, 300
    img = np.full((H, W, 3), 255, dtype=np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    disc = (xx - 110) ** 2 + (yy - 110) ** 2 <= 70 ** 2
    img[disc] = (200, 16, 46)
    leaf_cx, leaf_cy, rx, ry = 315, 110, 65, 70
    leaf = ((xx - leaf_cx) / rx) ** 2 + ((yy - leaf_cy) / ry) ** 2 <= 1
    t = np.clip((xx - (leaf_cx - rx)) / (2 * rx), 0, 1)[..., None]
    dark = np.array([30, 107, 58], float)
    light = np.array([124, 194, 66], float)
    grad = (dark * (1 - t) + light * t).astype(np.uint8)
    img[leaf] = grad[leaf]
    sun = (xx - 330) ** 2 + (yy - 240) ** 2 <= 22 ** 2
    img[sun] = (242, 194, 0)
    out = Image.fromarray(img, "RGB")
    d = ImageDraw.Draw(out)
    d.rectangle([160, 200, 290, 280], outline=(17, 17, 17), width=4)
    out.save(path)


if __name__ == "__main__":
    draw(Path(__file__).with_name("color_art.png"))
