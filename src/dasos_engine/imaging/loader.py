"""Load a raster image as an ink mask with a known physical scale.

Phase 0 limits: PNG/JPG only, no speckle removal, no SVG.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class InkMask:
    mask: np.ndarray  # bool, True where ink
    px_per_mm: float


def load_ink_mask(path: str | Path, *, threshold: int = 128, target_width_mm: float = 60.0) -> InkMask:
    if not 0 <= threshold <= 255:
        raise ValueError("threshold must be 0..255")
    if target_width_mm <= 0:
        raise ValueError("target_width_mm must be positive")
    with Image.open(path) as img:
        img.load()
        if img.mode in ("RGBA", "LA") or "transparency" in img.info:
            rgba = img.convert("RGBA")
            white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(white, rgba)
        gray = np.asarray(img.convert("L"))
    ink = gray < threshold  # dark ink on lighter background
    return InkMask(mask=ink, px_per_mm=gray.shape[1] / target_width_mm)
