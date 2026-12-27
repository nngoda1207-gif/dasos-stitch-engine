"""Thread palette and colour mathematics (sRGB <-> CIE Lab, delta-E 76).

The bundled palette is a GENERIC set of named colours for planning. It is not a
manufacturer's thread chart. Replace it with the thread chart you actually stock.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

DEFAULT_THREADS: list[dict] = [
    {"name": "Black", "hex": "#111111"},
    {"name": "White", "hex": "#F5F5F0"},
    {"name": "Red", "hex": "#C8102E"},
    {"name": "Yellow", "hex": "#F2C200"},
    {"name": "Dark green", "hex": "#1E6B3A"},
    {"name": "Light green", "hex": "#7CC242"},
    {"name": "Navy", "hex": "#1F3A5F"},
    {"name": "Sky blue", "hex": "#4FA3E0"},
    {"name": "Orange", "hex": "#F26B21"},
    {"name": "Purple", "hex": "#5B2A86"},
    {"name": "Brown", "hex": "#7A4A2A"},
    {"name": "Grey", "hex": "#8A8F98"},
    {"name": "Skin", "hex": "#E0AC89"},
    {"name": "Pink", "hex": "#F4A7B9"},
]

DELTA_E_ACCURATE = 8.0   # thread within this distance is shown as an accurate match
DELTA_E_MERGE = 6.0      # image clusters closer than this are the same colour


def hex_to_rgb(h: str) -> np.ndarray:
    h = h.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"colour must be #RRGGBB, got {h!r}")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


def rgb_to_hex(rgb) -> str:
    r, g, b = (int(round(float(v))) for v in np.clip(rgb, 0, 255))
    return f"#{r:02X}{g:02X}{b:02X}"


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """rgb: (..., 3) values 0..255 -> Lab (D65). Vectorised."""
    c = np.asarray(rgb, dtype=float) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = lin @ m.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def delta_e(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """CIE76 colour difference. Broadcasts over leading dimensions."""
    return np.sqrt(np.sum((np.asarray(lab1) - np.asarray(lab2)) ** 2, axis=-1))


@dataclass(frozen=True)
class Thread:
    index: int
    name: str
    hex: str
    lab: tuple[float, float, float]


class ThreadPalette:
    def __init__(self, threads: list[dict] | None = None, name: str = "generic-planning") -> None:
        items = threads if threads is not None else DEFAULT_THREADS
        if not items:
            raise ValueError("palette needs at least one thread")
        self.name = name
        self.threads: list[Thread] = []
        for i, t in enumerate(items):
            lab = srgb_to_lab(hex_to_rgb(t["hex"]))
            self.threads.append(Thread(i, str(t["name"]), t["hex"].upper(), tuple(float(v) for v in lab)))
        self._lab = np.array([t.lab for t in self.threads])

    def __len__(self) -> int:
        return len(self.threads)

    def nearest(self, lab) -> tuple[Thread, float]:
        d = delta_e(self._lab, np.asarray(lab, dtype=float))
        i = int(np.argmin(d))
        return self.threads[i], float(d[i])

    def to_dict(self) -> dict:
        return {"name": self.name,
                "threads": [{"index": t.index, "name": t.name, "hex": t.hex} for t in self.threads],
                "note": "Generic planning palette. Match to your own thread chart."}
