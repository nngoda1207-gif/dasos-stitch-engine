import numpy as np
import pytest

from dasos_engine.analysis.palette import (DEFAULT_THREADS, ThreadPalette, delta_e, hex_to_rgb,
                                           rgb_to_hex, srgb_to_lab)
from dasos_engine.analysis.quantize import detect_background, kmeans_lab, merge_close


def test_lab_reference_values():
    white = srgb_to_lab(np.array([255.0, 255, 255]))
    black = srgb_to_lab(np.array([0.0, 0, 0]))
    red = srgb_to_lab(np.array([255.0, 0, 0]))
    assert white == pytest.approx([100, 0, 0], abs=0.05)
    assert black == pytest.approx([0, 0, 0], abs=0.05)
    assert red == pytest.approx([53.24, 80.09, 67.20], abs=0.3)


def test_delta_e_identity_and_symmetry():
    a = srgb_to_lab(np.array([10.0, 120, 200]))
    b = srgb_to_lab(np.array([200.0, 30, 10]))
    assert float(delta_e(a, a)) == pytest.approx(0)
    assert float(delta_e(a, b)) == pytest.approx(float(delta_e(b, a)))
    assert float(delta_e(a, b)) > 20


def test_hex_roundtrip_and_validation():
    assert rgb_to_hex(hex_to_rgb("#c8102e")) == "#C8102E"
    with pytest.raises(ValueError):
        hex_to_rgb("red")


def test_nearest_thread_exact_match_and_palette_size():
    pal = ThreadPalette()
    assert len(pal) == len(DEFAULT_THREADS)
    red = next(t for t in pal.threads if t.name == "Red")
    thread, de = pal.nearest(red.lab)
    assert thread.name == "Red" and de == pytest.approx(0, abs=1e-6)
    assert pal.to_dict()["note"].startswith("Generic planning palette")


def test_kmeans_recovers_three_known_colours():
    rng = np.random.default_rng(1)
    truth = np.array([[20.0, 60, 30], [80, -20, 70], [95, 0, 5]])
    pts = np.vstack([t + rng.normal(0, 0.8, (400, 3)) for t in truth])
    centers, labels = kmeans_lab(pts, 3)
    for t in truth:
        assert np.min(np.linalg.norm(centers - t, axis=1)) < 2.0
    assert len(np.unique(labels)) == 3


def test_merge_close_combines_near_identical_clusters():
    lab = np.array([[50.0, 0, 0]] * 50 + [[50.5, 0.3, 0]] * 50 + [[90.0, 0, 0]] * 50)
    labels = np.array([0] * 50 + [1] * 50 + [2] * 50)
    merged = merge_close(labels, lab, threshold=6.0)
    assert len(np.unique(merged)) == 2


def test_background_detection():
    labels = np.zeros((20, 20), int)
    labels[5:15, 5:15] = 1
    means = {0: np.array([95.0, 0, 0]), 1: np.array([40.0, 50, 0])}
    assert detect_background(labels, means) == 0
    dark = {0: np.array([20.0, 0, 0]), 1: np.array([40.0, 50, 0])}
    assert detect_background(labels, dark) is None
