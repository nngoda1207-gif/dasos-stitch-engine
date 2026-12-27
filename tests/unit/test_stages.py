import math

import numpy as np
import pytest
from PIL import Image

from dasos_engine.core.geometry import polyline_length
from dasos_engine.core.types import StitchCommand, StitchType
from dasos_engine.imaging.loader import load_ink_mask
from dasos_engine.imaging.skeleton import skeletonize_mask, trace_skeleton
from dasos_engine.objects.model import EmbroideryObject
from dasos_engine.sequencing.order import sequence_polylines
from dasos_engine.shapes.classify import SATIN_MIN_WIDTH_MM, recommend_stitch_type
from dasos_engine.stitches.running import running_stitches


# --- imaging ---------------------------------------------------------------

def test_load_ink_mask_scale_and_threshold(tmp_path):
    arr = np.full((50, 100), 255, np.uint8)
    arr[20:23, 10:90] = 0
    path = tmp_path / "line.png"
    Image.fromarray(arr).save(path)
    raster = load_ink_mask(path, threshold=128, target_width_mm=50.0)
    assert raster.px_per_mm == pytest.approx(2.0)
    assert raster.mask.sum() == 3 * 80
    assert raster.mask[21, 50] and not raster.mask[0, 0]


def test_transparent_background_is_not_ink(tmp_path):
    rgba = np.zeros((20, 20, 4), np.uint8)
    rgba[8:10, 2:18] = [0, 0, 0, 255]
    path = tmp_path / "t.png"
    Image.fromarray(rgba, "RGBA").save(path)
    assert load_ink_mask(path, target_width_mm=20).mask.sum() == 2 * 16


def _covers_once(skel, paths):
    seen = [px for p in paths for px in p]
    # closed loops repeat their first pixel once at the end; discount that
    unique = set(seen)
    expected = {(int(r), int(c)) for r, c in np.argwhere(skel)}
    return unique == expected


def test_horizontal_line_traces_to_one_open_path():
    skel = np.zeros((5, 20), bool)
    skel[2, 3:13] = True
    paths = trace_skeleton(skel)
    assert len(paths) == 1 and len(paths[0]) == 10
    assert paths[0][0] in ((2, 3), (2, 12))


def test_ring_traces_to_closed_path():
    skel = np.zeros((12, 12), bool)
    skel[2, 2:10] = skel[9, 2:10] = True
    skel[2:10, 2] = skel[2:10, 9] = True
    paths = trace_skeleton(skel)
    assert len(paths) == 1
    p = paths[0]
    assert p[0] == p[-1] and len(p) == 28 + 1
    assert _covers_once(skel, paths)


def test_t_junction_covers_every_pixel_once():
    skel = np.zeros((15, 15), bool)
    skel[3, 2:13] = True
    skel[3:13, 7] = True
    paths = trace_skeleton(skel)
    seen = [px for p in paths for px in p]
    assert len(seen) == len(set(seen)) == int(skel.sum())


def test_skeletonize_keeps_thin_line_connected():
    mask = np.zeros((9, 40), bool)
    mask[3:6, 5:35] = True  # 3 px thick bar
    skel = skeletonize_mask(mask)
    assert skel.sum() >= 25 and skel.sum() <= 35


# --- classification --------------------------------------------------------

def test_classification_bands():
    assert recommend_stitch_type(0.4)[0] is StitchType.RUNNING
    assert recommend_stitch_type(SATIN_MIN_WIDTH_MM)[0] is StitchType.SATIN
    assert recommend_stitch_type(5.0)[0] is StitchType.SATIN
    assert recommend_stitch_type(7.5)[0] is StitchType.FILL
    assert recommend_stitch_type(None)[0] is StitchType.RUNNING
    with pytest.raises(ValueError):
        recommend_stitch_type(0)


# --- objects, sequencing, running stitches --------------------------------

def test_object_edits_do_not_mutate_original():
    o = EmbroideryObject("a", [[(0.0, 0.0), (1.0, 0.0)]])
    o2 = o.with_changes(stitch_type=StitchType.SATIN, stitch_length_mm=2.0)
    assert o.stitch_type is StitchType.RUNNING and o.stitch_length_mm is None
    assert o2.stitch_type is StitchType.SATIN and o2.stitch_length_mm == 2.0


def test_sequencing_reduces_travel_and_keeps_all_polylines():
    a = [(0.0, 0.0), (1.0, 0.0)]
    b = [(100.0, 0.0), (101.0, 0.0)]
    c = [(2.0, 0.0), (3.0, 0.0)]

    def travel(order):
        pen, total = (0.0, 0.0), 0.0
        for pl in order:
            total += math.dist(pen, pl[0])
            pen = pl[-1]
        return total

    naive = [a, b, c]
    ordered = sequence_polylines([a, b, c])
    assert sorted(i for i, _ in ordered) == [0, 1, 2]
    assert travel([pl for _, pl in ordered]) < travel(naive)


def test_running_straight_line_gives_expected_stitches():
    st = running_stitches([[(0.0, 0.0), (10.0, 0.0)]], 2.5)
    assert st[0].cmd is StitchCommand.JUMP and (st[0].x, st[0].y) == (0, 0)
    assert st[-1].cmd is StitchCommand.TRIM and (st[-1].x, st[-1].y) == (100, 0)
    normal = [s for s in st if s.cmd is StitchCommand.NORMAL]
    assert [s.x for s in normal] == [25, 50, 75, 100]


def test_running_stitch_lengths_respect_limit_on_curve():
    circle = [(5 * math.cos(t), 5 * math.sin(t))
              for t in np.linspace(0, 2 * math.pi, 200)]
    st = running_stitches([circle], 2.5)
    for prev, cur in zip(st, st[1:]):
        if cur.cmd is StitchCommand.NORMAL:
            assert math.hypot(cur.x - prev.x, cur.y - prev.y) <= 25 + 1.5


def test_running_keeps_sharp_corners_as_stitch_points():
    from dasos_engine.core.geometry import resample_polyline_keep_corners
    pts = resample_polyline_keep_corners([(0.0, 0.0), (11.0, 0.0), (11.0, 11.0)], 2.5)
    assert (11.0, 0.0) in pts, pts
    # plain arc-length resampling does not hit the corner: this is the bug being guarded
    from dasos_engine.core.geometry import resample_polyline
    assert (11.0, 0.0) not in resample_polyline([(0.0, 0.0), (11.0, 0.0), (11.0, 11.0)], 2.5)


def test_douglas_peucker_removes_staircase_but_keeps_corner():
    from dasos_engine.core.geometry import douglas_peucker
    stair = [(i, i // 2) for i in range(20)] + [(19, 9 + j) for j in range(1, 11)]
    simp = douglas_peucker(stair, 1.0)
    assert len(simp) < len(stair) and simp[0] == stair[0] and simp[-1] == stair[-1]
    assert (19, 9) in simp
