import math

import numpy as np
import pytest

from dasos_engine.analysis import features as F
from dasos_engine.analysis.hatch import hatch_segments


def _measure_of(mask, ppm=10.0):
    H, W = mask.shape
    rgb = np.full((H, W, 3), 200.0)
    lab = np.full((H, W, 3), 60.0)
    return F.measure(mask, ppm, H, rgb, lab)


def _disc(size=200, r=30, c=(100, 100)):
    yy, xx = np.mgrid[0:size, 0:size]
    return (xx - c[0]) ** 2 + (yy - c[1]) ** 2 <= r * r


def test_disc_area_and_width():
    m = _measure_of(_disc(r=30))
    assert m.area_mm2 == pytest.approx(math.pi * 3 ** 2, rel=0.05)
    assert m.width_mm == pytest.approx(6.0, rel=0.1)
    assert m.elongation < 1.3


def test_long_band_is_elongated_and_angle_is_correct():
    mask = np.zeros((200, 200), bool)
    for t in range(0, 140):                      # thick diagonal down-right in image coordinates
        mask[20 + t - 3:20 + t + 4, 20 + t - 3:20 + t + 4] = True
    m = _measure_of(mask)
    assert m.elongation > 5
    assert m.angle_deg == pytest.approx(-45, abs=4)   # down-right on screen = -45 in design coords


def test_horizontal_band_has_zero_angle():
    mask = np.zeros((100, 200), bool)
    mask[45:55, 10:190] = True
    m = _measure_of(mask)
    assert abs(m.angle_deg) < 3
    assert m.width_mm == pytest.approx(1.0, abs=0.2)


def test_recommendations_follow_the_rules():
    def mk(width, area, elong, length=10.0, light=5.0):
        return F.RegionMeasure(area_px=1, area_mm2=area, width_mm=width, length_mm=length,
                               elongation=elong, angle_deg=0, bbox_mm=(0, 0, 1, 1), centroid_mm=(0, 0),
                               touches_border=False, lightness_range=light,
                               mean_rgb=(0, 0, 0), mean_lab=(0, 0, 0))
    assert F.recommend(mk(0.8, 5, 4), "stable")["stitch_type"] == "running"
    assert F.recommend(mk(3.0, 20, 4), "stable")["stitch_type"] == "satin"
    assert F.recommend(mk(6.0, 110, 1.2), "stable")["stitch_type"] == "fill"
    assert F.recommend(mk(2.5, 15, 4), "stretch")["stitch_type"] == "zigzag"
    assert F.recommend(mk(5.0, 60, 5, length=30), "stretch")["stitch_type"] == "bean"
    assert F.recommend(mk(1.6, 2, 1.1), "stable")["stitch_type"] == "satin"
    assert F.recommend(mk(6.0, 110, 1.2, light=30), "stable")["flags"] == ["gradient"]
    assert "fine_detail_on_stretch" in F.recommend(mk(0.9, 4, 3), "stretch")["flags"]


def test_density_and_count_formulas():
    m = F.RegionMeasure(area_px=1, area_mm2=120.0, width_mm=6, length_mm=40, elongation=1,
                        angle_deg=0, bbox_mm=(0, 0, 1, 1), centroid_mm=(0, 0), touches_border=False,
                        lightness_range=0, mean_rgb=(0, 0, 0), mean_lab=(0, 0, 0))
    dens, count = F.density_and_count("fill", m, "stable")
    assert count == round(120 / (0.4 * 3.0))
    assert dens["stitches_per_cm2"] == round(100 / (0.4 * 3.0))
    _, sat = F.density_and_count("satin", m, "stable")
    assert sat == round(2 * 40 / 0.4)
    _, run = F.density_and_count("running", m, "stable", running_mm=2.5)
    assert run == 16


def test_underlay_rules():
    assert F.underlay_for("running", 50, "stable")["required"] is False
    assert F.underlay_for("satin", 30, "stable")["type"] == "center_run"
    assert F.underlay_for("fill", 30, "stable")["type"] == "edge_run"
    assert "zigzag underlay" in F.underlay_for("fill", 30, "stretch")["reason"]
    assert F.underlay_for("satin", 1.0, "stable")["required"] is False


def test_hatch_horizontal_stays_inside_mask():
    mask = np.zeros((100, 200), bool)
    mask[20:80, 20:180] = True
    segs = hatch_segments(mask, 0.0, 1.0, ppm=10.0, height_px=100)
    assert len(segs) >= 4
    for (x0, y0), (x1, y1) in segs:
        assert abs(y0 - y1) < 1e-6                  # horizontal
        mid_x, mid_y = (x0 + x1) / 2, (y0 + y1) / 2
        col, row = round(mid_x * 10), round(99 - mid_y * 10)
        assert mask[row, col]


def test_hatch_vertical_at_ninety_degrees():
    mask = np.zeros((100, 200), bool)
    mask[20:80, 20:180] = True
    segs = hatch_segments(mask, 90.0, 2.0, ppm=10.0, height_px=100)
    assert segs and all(abs(x0 - x1) < 1e-6 for (x0, _), (x1, _) in segs)


def test_hatch_rejects_bad_spacing_and_handles_empty():
    assert hatch_segments(np.zeros((10, 10), bool), 0, 1.0, 10.0, 10) == []
    with pytest.raises(ValueError):
        hatch_segments(np.ones((10, 10), bool), 0, 0, 10.0, 10)
