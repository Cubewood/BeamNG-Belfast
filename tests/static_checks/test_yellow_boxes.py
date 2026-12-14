"""I-009: the yellow box check (qa/static_checks/yellow_boxes.py) on the fixture level, with box paint planted by hand.
The planted paint is built here from the rules (border 0.1 m inside the outline, diagonals at 45 degrees, 2.0 m apart), not by MapNG.

    uv run --no-project --python 3.12 --with numpy --with shapely --with pytest --with pillow --with pyyaml python -m pytest tests/static_checks/test_yellow_boxes.py -q
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString, Polygon

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "qa"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixture as fx  # noqa: E402
from static_checks import yellow_boxes as YB  # noqa: E402
from static_checks.level import DecalRoad, OsmFeature, load_level  # noqa: E402

MAT = "uk_solid_yellow_cubewood"
ID = "623116761"


@pytest.fixture()
def lv(tmp_path):
    z, o = fx.build(tmp_path, fx.Spec())
    return load_level(z, o)


def outline(x0=-30.0, y0=70.0, w=14.0, h=8.0):
    return [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]


def add_box(lv, pts, wid=ID, tags=None):
    xy = np.array(pts + [pts[0]], dtype=float)
    lv.osm.append(OsmFeature(wid, "road_marking", tags or {"road_marking": "box_junction"}, xy, [(0.0, 0.0)] * len(xy)))


def plant(lv, pts, wid=ID, spacing=2.0, border=True, hatch=True, skip_edge=None, material=MAT, wobble=None):
    """Border stretches 0.1 m inside the (rectangular) outline and 45-degree diagonals `spacing` apart clipped to it."""
    poly = Polygon(pts)
    inner = poly.buffer(-0.1, join_style=2)
    ring = list(inner.exterior.coords)[:-1]
    # the buffer's ring may start anywhere and run either way: take the edges as they come
    n = 0
    if border:
        for i in range(len(ring)):
            if skip_edge == i:
                continue
            a, b = ring[i], ring[(i + 1) % len(ring)]
            n += 1
            nodes = [a, b] if wobble is None or i != wobble[0] else [a, (b[0] + wobble[1], b[1] + wobble[1])]
            lv.roads.append(DecalRoad(f"uk_box_b_w{wid}_{n}", material, np.array([[x, y, 10.0, 0.2667] for x, y in nodes])))
    if hatch:
        minx, miny, maxx, maxy = inner.bounds
        k = 0
        for sign in (1, -1):
            c = (minx + maxx) / 2 * sign * -1 + (miny + maxy) / 2       # a line of each family through the centre
            for t in np.arange(-60, 60, spacing * np.sqrt(2)):
                # points (x, y) with y - sign * x = c + t
                p0 = (minx - 30, sign * (minx - 30) + c + t)
                p1 = (maxx + 30, sign * (maxx + 30) + c + t)
                seg = LineString([p0, p1]).intersection(inner)
                if seg.is_empty or seg.length < 0.25:
                    continue
                a, b = list(seg.coords)[0], list(seg.coords)[-1]
                k += 1
                lv.roads.append(DecalRoad(f"uk_box_h_w{wid}_{k}", material, np.array([[a[0], a[1], 10.0, 0.2], [b[0], b[1], 10.0, 0.2]])))


def kinds(findings):
    return sorted({f["kind"] for f in findings})


def run(lv, boxes=frozenset({ID})):
    return YB.check_yellow_boxes(lv, set(boxes))


def test_a_painted_box_is_a_pass_and_reports_what_it_measured(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts)
    f, info = run(lv)
    assert f == [], f
    assert info["mapped"] == 1 and info["expected"] == 1 and info["painted"] == 1
    b = info["boxes"][0]
    assert b["border_pieces"] == 4 and b["diagonals"] >= 10 and b["spacing_m"] == 2.0
    assert abs(b["border_painted_m"] - 2 * (13.8 + 7.8)) < 0.05 and b["border_bare_m"] == 0
    assert abs(b["diagonal_m"] - b["diagonal_expected_m"]) < 0.1 * b["diagonal_expected_m"]
    assert b["hatch_max_distance_m"] <= 1.0 + 0.3


def test_a_wide_box_has_the_wide_spacing(lv):
    pts = outline(w=22, h=12)
    add_box(lv, pts)
    plant(lv, pts, spacing=2.5)
    f, info = run(lv)
    assert f == [] and info["boxes"][0]["spacing_m"] == 2.5
    # the same box hatched at 2.0 m is wrong
    lv.roads = [r for r in lv.roads if not r.name.startswith("uk_box_")]
    plant(lv, pts, spacing=2.0)
    f, _ = run(lv)
    assert "yellow-box-hatch-spacing" in kinds(f)


def test_nothing_mapped_nothing_painted_is_a_pass(lv):
    f, info = run(lv, boxes=set())
    assert f == [] and info["mapped"] == 0 and info["painted"] == 0


def test_a_mapped_box_with_no_paint_fails(lv):
    add_box(lv, outline())
    f, _ = run(lv)
    assert kinds(f) == ["yellow-box-missing"] and f[0]["severity"] == "high"


def test_a_border_with_one_side_missing_fails(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts, skip_edge=1)
    f, info = run(lv)
    assert "yellow-box-border-short" in kinds(f)
    assert info["boxes"][0]["border_bare_m"] > 5


def test_a_border_that_strays_from_the_outline_fails(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts, wobble=(0, 1.0))
    f, _ = run(lv)
    assert "yellow-box-border-off" in kinds(f)


def test_a_box_with_a_border_and_no_hatch_fails(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts, hatch=False)
    f, _ = run(lv)
    assert kinds(f) == ["yellow-box-hatch-gap"]


def test_a_hatch_that_covers_only_part_of_the_box_fails(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts)
    drop = [r for r in lv.roads if r.name.startswith("uk_box_h_") and r.xy[:, 0].mean() > -23]
    assert drop
    lv.roads = [r for r in lv.roads if r not in drop]
    f, _ = run(lv)
    assert "yellow-box-hatch-gap" in kinds(f)


def test_a_diagonal_that_runs_out_of_the_outline_fails(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts)
    h = next(r for r in lv.roads if r.name.startswith("uk_box_h_"))
    h.nodes[1, :2] += (h.nodes[1, :2] - h.nodes[0, :2]) / np.hypot(*(h.nodes[1, :2] - h.nodes[0, :2])) * 2.0   # 2 m too long
    f, _ = run(lv)
    assert "yellow-box-hatch-outside" in kinds(f)


def test_diagonals_that_do_not_cross_at_a_right_angle_fail(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts)
    for r in lv.roads:
        if r.name.startswith("uk_box_h_") and r.xy[1][1] - r.xy[0][1] < 0:    # one family tilted a little
            r.nodes[1, 1] += 0.2 * (r.nodes[1, 0] - r.nodes[0, 0])
    f, _ = run(lv)
    assert "yellow-box-hatch-angle" in kinds(f)


def test_paint_with_no_mapped_box_fails(lv):
    plant(lv, outline())
    f, _ = run(lv, boxes=set())
    assert kinds(f) == ["yellow-box-untagged"] and f[0]["where"] == f"way {ID}"


def test_paint_for_a_box_outside_the_map_margin_fails_and_the_box_is_not_expected(lv):
    far = outline(x0=250.0)                      # the fixture's map is 512 m: its road margin starts at 248.3
    add_box(lv, far)
    f, info = run(lv)
    assert f == [] and info["mapped"] == 1 and info["expected"] == 0
    plant(lv, far)
    f, _ = run(lv)
    assert kinds(f) == ["yellow-box-untagged"]


def test_the_wrong_material_fails(lv):
    pts = outline()
    add_box(lv, pts)
    plant(lv, pts, material="uk_solid_white_cubewood")
    f, _ = run(lv)
    assert kinds(f) == ["yellow-box-material"]


def test_a_box_that_is_too_small_or_crosses_itself_is_not_expected(lv):
    add_box(lv, outline(w=1.5, h=1.5), wid="1")
    add_box(lv, [(0, 70), (10, 80), (10, 70), (0, 80)], wid="2")
    f, info = run(lv, boxes={"1", "2"})
    assert f == [] and info["mapped"] == 2 and info["expected"] == 0


def test_a_feature_that_is_not_in_the_mapped_set_is_ignored(lv):
    add_box(lv, outline(), tags={"road_marking": "restriction", "pattern": "crosshatch"})
    f, info = run(lv, boxes=set())
    assert f == [] and info["mapped"] == 0


def test_no_node_or_mapng_means_the_check_did_not_run(lv):
    f, _ = YB.check_yellow_boxes(lv, None)
    assert kinds(f) == ["check-not-run"]


@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "third_party" / "mapng" / "services" / "ukYellowBoxes.js").exists(),
                    reason="needs node and the patched MapNG checkout")
def test_the_node_runner_reads_tags_as_mapng_does(tmp_path):
    ring = [{"lat": 54.6, "lng": -5.9}, {"lat": 54.6, "lng": -5.8999}, {"lat": 54.6001, "lng": -5.8999}, {"lat": 54.6, "lng": -5.9}]
    open_ring = ring[:3]
    osm = [{"id": "1", "type": "road_marking", "tags": {"road_marking": "box_junction"}, "geometry": ring},
           {"id": "2", "type": "road_marking", "tags": {"road_marking": "restriction", "pattern": "crosshatch", "reason": "junction"}, "geometry": ring},
           {"id": "3", "type": "road_marking", "tags": {"road_marking": "restriction", "pattern": "crosshatch"}, "geometry": ring},
           {"id": "4", "type": "road_marking", "tags": {"road_marking": "box_junction"}, "geometry": open_ring},
           {"id": "5", "type": "road", "tags": {"highway": "residential", "road_marking": "box_junction"}, "geometry": ring}]
    p = tmp_path / "osm.json"
    p.write_text(json.dumps(osm), encoding="utf-8")
    assert YB.read_boxes(p, None) == {"1", "2"}
