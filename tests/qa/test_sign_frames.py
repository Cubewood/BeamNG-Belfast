"""T-409: the pure parts of qa/sign_frames.py (road walk-back, projection, zoom crop, pass rule). No game, no model."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image
from shapely.geometry import LineString
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "qa"))
sys.path.insert(0, str(ROOT / "tools"))
import sign_frames as sf  # noqa: E402


class Way:
    def __init__(self, tags=None):
        self.tags = tags or {}


def net(*lines, tags=None):
    ls = [LineString(p) for p in lines]
    return [Way((tags or [{}] * len(lines))[i]) for i in range(len(lines))], ls, STRtree(ls)


def test_every_face_in_the_rules_has_a_ground_truth_label_except_the_unplaced():
    faces = set(yaml.safe_load((ROOT / "rules" / "uk_signs.yaml").read_text(encoding="utf-8"))["faces"])
    assert faces == set(sf.TRUTH)
    assert {k for k, _ in sf.TRUTH.values()} <= set(sf.KINDS)


def test_walk_back_follows_one_straight_way():
    ways, lines, tree = net([(0, 0), (100, 0)])
    pts = sf.walk_back(ways, lines, tree, 0, 60.0, 1.0, 20.0)
    assert pts[0] == pytest.approx((40.0, 0.0)) and pts[-1] == pytest.approx((60.0, 0.0))


def test_walk_back_runs_on_into_the_way_that_joins_and_turns_least():
    # sign on way 0 (x 0..10, eastwards); behind it way 1 arrives from the west, way 2 from the south (a sharper turn)
    ways, lines, tree = net([(0, 0), (10, 0)], [(-30, 0), (0, 0)], [(0, -30), (0, 0)])
    pts = np.array(sf.walk_back(ways, lines, tree, 0, 8.0, 1.0, 20.0))
    assert pts[0] == pytest.approx((-12.0, 0.0), abs=1e-6) and np.allclose(pts[:, 1], 0.0)


def test_walk_back_does_not_use_a_one_way_road_against_its_direction():
    ways, lines, tree = net([(0, 0), (10, 0)], [(-30, 0), (0, 0)], tags=[{}, {"oneway": "-1"}])
    assert sf.walk_back(ways, lines, tree, 0, 8.0, 1.0, 20.0) is None


def test_walk_back_gives_up_when_the_road_is_too_short():
    ways, lines, tree = net([(0, 0), (10, 0)])
    assert sf.walk_back(ways, lines, tree, 0, 8.0, 1.0, 20.0) is None


def test_projection_puts_a_point_straight_ahead_in_the_middle_and_one_to_the_left_left_of_it():
    cam = {"x": 0, "y": 0, "z": 1, "heading_deg": 90.0, "pitch_deg": 0.0, "fov_deg": 55}      # looking east
    x, y = sf.project(cam, (20, 0, 1))
    assert (x, y) == pytest.approx((640, 360))
    x2, _ = sf.project(cam, (20, 5, 1))                  # north of an eastward view = left
    assert x2 < 640
    assert sf.project(cam, (-20, 0, 1)) is None          # behind the camera


def test_zoom_crop_is_the_frame_region_round_the_sign_enlarged(tmp_path):
    img = Image.new("RGB", sf.FRAME, (10, 10, 10))
    img.paste((250, 0, 0), (600, 330, 680, 390))
    path = tmp_path / "f.png"
    img.save(path)
    cam = {"x": 0, "y": 0, "z": 1, "heading_deg": 90.0, "pitch_deg": 0.0, "fov_deg": 55}
    z = sf.zoom_frame(path, cam, (20, 0, 1))
    assert z.size == sf.FRAME
    assert z.getpixel((640, 360))[0] > 200                # the red patch fills the middle


def test_a_frame_passes_when_the_placed_sign_is_among_those_named():
    ok = {"signs": [{"kind": "other_sign", "speed_mph": 0, "text": ""}, {"kind": "give_way", "speed_mph": 0, "text": ""}]}
    assert sf.frame_passes("give_way", 0, ok)[0]
    assert not sf.frame_passes("stop", 0, ok)[0]
    assert not sf.frame_passes("stop", 0, {"signs": []})[0]


def test_a_speed_sign_needs_the_right_number():
    r = {"signs": [{"kind": "speed_limit", "speed_mph": 30, "text": ""}]}
    assert sf.frame_passes("speed_limit", 30, r)[0]
    ok, why = sf.frame_passes("speed_limit", 40, r)
    assert not ok and "30" in why


def test_summary_counts_per_face():
    manifest = {"shots": [
        {"id": "a", "route": "give_way_602", "sign": {"expected_kind": "give_way", "expected_speed_mph": 0}, "image": "a.jpg"},
        {"id": "b", "route": "give_way_602", "sign": {"expected_kind": "give_way", "expected_speed_mph": 0}, "image": "b.jpg"}]}
    results = {"frames": {"a": {"result": {"signs": [{"kind": "give_way", "speed_mph": 0, "text": ""}], "no_sign_visible": False}},
                          "b": {"result": {"signs": [], "no_sign_visible": True}}}}
    s = sf.summarise(manifest, results)
    assert s["per_face"]["give_way_602"] == {"frames": 2, "passed": 1, "failed": 1}
    assert [d["id"] for d in s["disagreements"]] == ["b"]
