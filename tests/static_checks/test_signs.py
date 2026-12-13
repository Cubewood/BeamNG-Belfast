"""T-409: the sign facing and side check (qa/static_checks/signs.py) on the fixture level, with sign plates planted by hand.
No zip of a real level, no game. The fixture's road A runs west-east at y = 0 (two-way); C runs eastwards at y = 40 (one-way).
Left-hand traffic: the nearside of eastbound traffic is its north (+y) side.

    uv run --no-project --python 3.12 --with numpy --with shapely --with pytest --with pillow --with pyyaml python -m pytest tests/static_checks/test_signs.py -q
"""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "qa"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixture as fx  # noqa: E402
from static_checks import checks as ck  # noqa: E402
from static_checks import cli  # noqa: E402
from static_checks import signs as S  # noqa: E402
from static_checks.level import load_level  # noqa: E402

C = ck.cfg(None)
SHAPE = "/levels/{}/art/uk_signs_cubewood/uk_sign_{}_cubewood.dae"


def matrix(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return [c, s, 0, -s, c, 0, 0, 0, 1]


def yaw_for_travel(dx, dy):
    """MapNG: the face looks along local -Y; yaw = atan2(-dx, dy) for travel (dx, dy)."""
    return math.atan2(-dx, dy)


def sign(kind, face, x, y, travel, i=0, offset_deg=0.0):
    yaw = yaw_for_travel(*travel) + math.radians(offset_deg)
    return {"class": "TSStatic", "name": f"sign_{kind}_{i}", "persistentId": f"p{kind}{i}", "__parent": "signs",
            "position": [x, y, 10.0], "rotationMatrix": matrix(yaw), "shapeName": SHAPE.format(fx.NAME, face)}


@pytest.fixture()
def lv(tmp_path):
    z, o = fx.build(tmp_path, fx.Spec())
    return load_level(z, o)


def run(lv, *objs):
    lv.objects = [o for o in lv.objects if not str(o.get("name", "")).startswith("sign_")] + list(objs)
    found, info = S.check_sign_facing(lv, C)
    # the fixture zip has no sign shapes; the shape check has its own tests below
    return [f for f in found if f["kind"] != "sign-shape-orientation"], info


def test_the_normal_is_minus_local_y():
    n = S.face_normal({"rotationMatrix": matrix(yaw_for_travel(1, 0))})
    assert n[0] == pytest.approx(-1) and n[1] == pytest.approx(0)       # faces west, towards eastbound traffic
    n = S.face_normal({"rotationMatrix": matrix(yaw_for_travel(0, 1))})
    assert n[0] == pytest.approx(0) and n[1] == pytest.approx(-1)


def test_a_sign_facing_the_traffic_on_the_nearside_passes(lv):
    found, info = run(lv, sign("speed", "speed_30", 50, 5.0, (1, 0)),            # eastbound, left of the road: north
                      sign("speed", "speed_30", 80, -5.0, (-1, 0), i=1))         # westbound, left of it: south
    assert found == []
    assert info["by_kind"]["speed"] == {"placed": 2, "ok": 2, "failed": 0}


def test_a_sign_within_the_tolerance_passes_and_beyond_it_fails(lv):
    found, _ = run(lv, sign("give_way", "give_way_602", 50, 5.0, (1, 0), offset_deg=25))
    assert found == []
    found, info = run(lv, sign("give_way", "give_way_602", 50, 5.0, (1, 0), offset_deg=45))
    assert [f["kind"] for f in found] == ["sign-no-road"]          # no road runs within 30 degrees of that axis
    assert info["by_kind"]["give_way"]["failed"] == 1


def test_a_sign_with_its_back_to_the_traffic_fails(lv):
    # a west-facing... turned to face east: its back is to eastbound traffic, its face to westbound traffic on the north side (the
    # wrong side for them)
    found, _ = run(lv, sign("speed", "speed_30", 50, 5.0, (-1, 0)))
    assert [f["kind"] for f in found] == ["sign-wrong-side"]
    assert found[0]["value"] == pytest.approx(5.0)


def test_a_sign_on_the_offside_fails(lv):
    found, _ = run(lv, sign("speed", "speed_30", 50, -5.0, (1, 0)))
    assert [f["kind"] for f in found] == ["sign-wrong-side"]


def test_a_sign_across_every_road_fails(lv):
    found, _ = run(lv, sign("speed", "speed_30", 300, 300, (1, 0)))
    assert [f["kind"] for f in found] == ["sign-no-road"]


def test_one_way_signs_follow_the_permitted_direction(lv):
    # C is one-way eastwards. A one_way sign faces the permitted traffic (east); a no_entry faces the wrong-way traffic (west)
    ok, _ = run(lv, sign("one_way", "one_way_652", 60, 45.0, (1, 0)),
                sign("no_entry", "no_entry_616", 100, 35.0, (-1, 0), i=1))
    assert ok == []
    bad, _ = run(lv, sign("one_way", "one_way_652", 60, 35.0, (-1, 0)),                 # told westbound traffic it is one-way
                 sign("no_entry", "no_entry_616", 100, 45.0, (1, 0), i=1))              # told eastbound traffic no entry
    assert sorted(f["kind"] for f in bad) == ["sign-wrong-direction", "sign-wrong-direction"]


def test_posts_and_other_objects_are_not_signs(lv):
    post = sign("post", "post", 50, 5.0, (1, 0))
    post["shapeName"] = SHAPE.format(fx.NAME, "post")
    other = {"class": "TSStatic", "name": "sign_speed_9", "position": [1, 1, 1], "shapeName": "/art/shapes/stock/ok.dae"}
    found, info = run(lv, post, other)
    assert found == [] and info["signs"] == 0


def test_the_cli_runs_the_signs_step(tmp_path):
    z, o = fx.build(tmp_path, fx.Spec())
    assert "signs" in cli.ALL_CHECKS
    res = cli.run_checks(z, o, only=("signs",), budget_path=None, out_dir=tmp_path / "out", log=lambda *a, **k: None)
    assert res["doc"]["info"]["signs"]["signs"] == 0 and res["doc"]["findings"] == []


def _layout(U, rules, face_id):
    return U.face_layout(face_id, rules["faces"][face_id], rules["sizes"][U._size_key(face_id, rules)]["size_dimension"])


def test_the_shipped_plate_shapes_face_minus_y():
    from pipeline import uk_signs as U
    rules = U.load_rules()
    for face_id, face in rules["faces"].items():
        mesh = U.plate_mesh(_layout(U, rules, face_id))
        mats = {s: f"m_{s}" for s in mesh.tris}
        assert S._shape_front_problems(U.dae_text(mesh, mats)) == [], face_id


def test_a_plate_wound_the_wrong_way_is_found():
    from pipeline import uk_signs as U
    rules = U.load_rules()
    face_id = "give_way_602"
    mesh = U.plate_mesh(_layout(U, rules, face_id))
    mesh.tris["MESH_MATERIAL_0"] = [(a, c, b) for a, b, c in mesh.tris["MESH_MATERIAL_0"]]
    problems = S._shape_front_problems(U.dae_text(mesh, {s: f"m_{s}" for s in mesh.tris}))
    assert problems and "wound toward +Y" in problems[0]
