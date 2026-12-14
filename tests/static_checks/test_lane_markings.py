"""T-410: the lane-line check (qa/static_checks/lane_markings.py) on the fixture level, with lane-line decals planted by hand.
Road A runs west-east at y = 0 (x -200..200, id 1001_seg_0), meeting B at (0, 0) and D at (-150, 0); left of A's direction is +y.

    uv run --no-project --python 3.12 --with numpy --with shapely --with pytest --with pillow --with pyyaml python -m pytest tests/static_checks/test_lane_markings.py -q
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "qa"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixture as fx  # noqa: E402
from static_checks import checks as ck  # noqa: E402
from static_checks import lane_markings as LM  # noqa: E402
from static_checks.level import DecalRoad, load_level  # noqa: E402

C = ck.cfg(None)
WAY = "1001_seg_0"
CUT = [(-200, -156), (-144, -6), (6, 200)]   # 10 m cut out round each crossing road


@pytest.fixture()
def lv(tmp_path):
    z, o = fx.build(tmp_path, fx.Spec())
    return load_level(z, o)


def plant(lv, code, runs, y, material="uk_solid_white_cubewood", name_extra=""):
    """Lane-line decals along y from the x-ranges in runs (a piece per range, `_n` suffix from the second)."""
    for k, (x0, x1) in enumerate(runs):
        xs = np.arange(x0, x1 + 0.1, 2.0)
        nodes = np.array([[x, y, 10.0, 0.33] for x in xs])
        suffix = f"_{k + 1}" if len(runs) > 1 else ""
        lv.roads.append(DecalRoad(f"uk_{code}_w{WAY}_1{suffix}", material, nodes))


def kinds(findings):
    return sorted({f["kind"] for f in findings})


def run(lv, specs):
    return LM.check_lane_lines(lv, C, specs)


def test_nothing_tagged_nothing_placed_is_a_pass(lv):
    f, info = run(lv, {})
    assert f == [] and info["tagged_sides"] == 0 and info["placed_sides"] == 0


def test_placed_over_the_tagged_length_is_a_pass_and_reports_both_lengths(lv):
    # cut at D (x -150) and B (x 0) by their carriageways (3 m each side of the centre) and the paint cut's 2 m margin
    plant(lv, "bus_l", CUT, 3.0)
    f, info = run(lv, {WAY: [{"kind": "bus", "side": "left"}]})
    assert f == [], f
    assert info["tagged_sides"] == 1 and info["placed_sides"] == 1
    assert info["tagged_m"] == pytest.approx(400, abs=0.1)
    assert info["placed_m"] == pytest.approx(44 + 138 + 194, abs=0.5)
    (w,) = info["ways"]
    assert w["allow_m"] == 48.0, "two interior junctions (D at -150, B at 0), each an untagged 14 m way plus 2 x (2 m margin + 3 m kerb return); no dead-end allowance"


def test_a_gap_that_no_junction_explains_fails_even_when_the_total_is_within_tolerance(lv):
    plant(lv, "bus_l", [(-200, -156), (-144, 58), (82, 200)], 3.0)      # 24 m out at x 58..82, B is at 0
    f, info = run(lv, {WAY: [{"kind": "bus", "side": "left"}]})
    assert kinds(f) == ["lane-line-gap"], f
    assert "58" in f[0]["detail"] or "57" in f[0]["detail"] or "59" in f[0]["detail"]
    assert info["ways"][0]["placed_m"] > info["ways"][0]["tagged_m"] - info["ways"][0]["allow_m"], "the totals alone would pass it"


def test_a_line_that_is_too_short_fails(lv):
    plant(lv, "bus_l", [(-100, 100)], 3.0)
    f, _ = run(lv, {WAY: [{"kind": "bus", "side": "left"}]})
    assert kinds(f) == ["lane-line-gap", "lane-line-short"]      # two 100 m ends with no junction by them
    assert next(x for x in f if x["kind"] == "lane-line-short")["value"] == pytest.approx(200, abs=1)


def test_a_tag_with_no_decal_fails(lv):
    f, info = run(lv, {WAY: [{"kind": "yellow_double", "side": "right"}]})
    assert kinds(f) == ["lane-line-missing"] and f[0]["value"] == pytest.approx(400, abs=0.1)
    assert info["placed_sides"] == 0


def test_a_decal_with_no_tag_fails(lv):
    plant(lv, "yd_r", [(-100, 100)], -3.0, "uk_double_yellow_1018_1_cubewood")
    f, _ = run(lv, {})
    assert kinds(f) == ["lane-line-untagged"]
    # a different kind or side than the tag asks for is untagged too
    f, _ = run(lv, {WAY: [{"kind": "yellow_double", "side": "left"}]})
    assert kinds(f) == ["lane-line-missing", "lane-line-untagged"]


def test_a_line_on_the_wrong_side_fails(lv):
    plant(lv, "bus_l", CUT, -3.0)       # tagged left, drawn on the right
    f, _ = run(lv, {WAY: [{"kind": "bus", "side": "left"}]})
    assert kinds(f) == ["lane-line-wrong-side"]
    lv.roads.clear()
    plant(lv, "bus_r", CUT, -3.0)       # right is -y for an eastbound way
    f, _ = run(lv, {WAY: [{"kind": "bus", "side": "right"}]})
    assert f == []


def test_a_line_that_runs_on_past_the_tag_fails(lv):
    plant(lv, "bus_l", [(-200, 200), (-200, 200), (-200, 200)], 3.0)      # the same stretch three times: 1200 m along a 400 m way
    f, _ = run(lv, {WAY: [{"kind": "bus", "side": "left"}]})
    assert "lane-line-long" in kinds(f)


def test_the_wrong_material_fails(lv):
    plant(lv, "ys_l", CUT, 3.0, "uk_solid_white_cubewood")
    f, _ = run(lv, {WAY: [{"kind": "yellow_single", "side": "left"}]})
    assert kinds(f) == ["lane-line-material"]


def test_the_map_margin_and_dead_ends_get_no_allowance(lv):
    # E runs x 20..180 at y -120, on its own: tagged for its whole length, no junction to trim at
    plant_e = lambda x0, x1: lv.roads.append(DecalRoad("uk_cym_l_w1005_seg_0_1", "uk_solid_white_cubewood",
                                                       np.array([[x, -117.0, 10, 0.2] for x in np.arange(x0, x1 + 0.1, 2.0)])))
    plant_e(20, 170)                                                      # 10 m short at the far end
    f, _ = run(lv, {"1005_seg_0": [{"kind": "cycle_mandatory", "side": "left"}]})
    assert kinds(f) == ["lane-line-gap", "lane-line-short"]
    lv.roads.pop()
    plant_e(20, 180)
    f, _ = run(lv, {"1005_seg_0": [{"kind": "cycle_mandatory", "side": "left"}]})
    assert f == []


def test_no_specs_means_the_check_did_not_run(lv):
    f, _ = LM.check_lane_lines(lv, C, None)
    assert kinds(f) == ["check-not-run"]


@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "third_party" / "mapng" / "services" / "ukLaneMarkings.js").exists(),
                    reason="needs node and the patched MapNG checkout")
def test_the_node_runner_reads_tags_as_mapng_does(tmp_path):
    osm = [{"id": "5_seg_0", "type": "road", "tags": {"highway": "tertiary", "busway:left": "lane", "cycleway:right": "lane",
                                                    "cycleway:right:lane": "exclusive"}, "geometry": []},
           {"id": "6_seg_0", "type": "road", "tags": {"highway": "tertiary"}, "geometry": []},
           {"id": "7_seg_0", "type": "road", "tags": {"highway": "footway", "busway:left": "lane"}, "geometry": []}]
    p = tmp_path / "osm.json"
    p.write_text(json.dumps(osm), encoding="utf-8")
    specs = LM.read_specs(p, None)
    assert specs == {"5_seg_0": [{"kind": "bus", "side": "left"}, {"kind": "cycle_mandatory", "side": "right"}]}


def test_a_way_the_export_may_trim_away_entirely_needs_no_line(lv):
    # D is 40 m long with a junction at each end (A and C): a line is wanted, and its absence is a finding
    f, info = run(lv, {"1004_seg_0": [{"kind": "bus", "side": "left"}]})
    assert kinds(f) == ["lane-line-missing"] and not info.get("trimmed_away")
    # shortened to 8 m with the same two junctions: the end allowances (12 m each) cover all of it
    d = next(o for o in lv.osm if o.id == "1004_seg_0")
    d.xy = np.array([d.xy[0], d.xy[0] + (d.xy[1] - d.xy[0]) / np.hypot(*(d.xy[1] - d.xy[0])) * 8.0])
    f, info = run(lv, {"1004_seg_0": [{"kind": "bus", "side": "left"}]})
    assert f == [] and info["trimmed_away"] == 1
    assert info["ways"][0]["fully_trimmable"] is True


def test_a_duplicate_object_name_is_reported(lv):
    assert LM.check_duplicate_names(lv) == []
    plant(lv, "bus_l", [(-100, 100)], 3.0)
    plant(lv, "bus_l", [(-100, 100)], 3.0)            # the same name again, as two road folders once produced
    lv.objects.append({"class": "TSStatic", "name": "sign1", "position": [1, 2, 3]})   # the fixture already has a sign1
    f = LM.check_duplicate_names(lv)
    assert [x["kind"] for x in f] == ["duplicate-object-name", "duplicate-object-name"]
    assert {x["where"] for x in f} == {f"uk_bus_l_w{WAY}_1", "sign1"} and all(x["severity"] == "high" for x in f)
