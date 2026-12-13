"""T-409: the UK sign shapes and materials in an exported level (tools/mapng_export.py add_uk_signs). No network, no MapNG run, no game."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import mapng_export as me  # noqa: E402

LEVEL = "uk_test"
PREFIX = f"levels/{LEVEL}/art/uk_signs_cubewood/"


def _shape(face):
    return f"/levels/{LEVEL}/art/uk_signs_cubewood/uk_sign_{face}_cubewood.dae"


def _zip(path: Path, faces: list[str]) -> Path:
    objs = [{"class": "TSStatic", "name": f"sign_x_{i}", "shapeName": _shape(f)} for i, f in enumerate(faces)]
    objs.append({"class": "TSStatic", "name": "other", "shapeName": "/art/shapes/stock/ok.dae"})
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"levels/{LEVEL}/info.json", json.dumps({"roadRules": {"rightHandDrive": True}, "region": "europe"}))
        z.writestr(f"levels/{LEVEL}/main/MissionGroup/signs/items.level.json", "\n".join(json.dumps(o) for o in objs) + "\n")
    return path


def _fake_builder(faces: list[str], drop: str | None = None, bad_material: bool = False):
    calls = []

    def build(level: str, build_dir: Path) -> Path:
        calls.append(level)
        folder = build_dir / me.UK_SIGN_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        mats = {"uk_sign_metal_cubewood": {"name": "uk_sign_metal_cubewood", "class": "Material"}}
        for f in faces:
            name = f"uk_sign_{f}_cubewood"
            tex = f"{name}.color.png"
            mats[name] = {"name": name, "class": "Material", "Stages": [{"baseColorMap": f"/levels/{level}/art/uk_signs_cubewood/{tex}"}]}
            (folder / tex).write_bytes(b"\x89PNG")
            used = "nope" if bad_material else name
            if f != drop:
                dae = (f'<COLLADA><library_materials><material id="Mat1" name="{used}"/>'
                       f'<material id="Mat2" name="uk_sign_metal_cubewood"/></library_materials></COLLADA>')
                (folder / f"uk_sign_{f}_cubewood.dae").write_text(dae, encoding="utf-8")
        (folder / "uk_sign_post_cubewood.dae").write_text(
            '<COLLADA><library_materials><material id="Mat1" name="uk_sign_metal_cubewood"/></library_materials></COLLADA>', encoding="utf-8")
        (folder / "main.materials.json").write_text(json.dumps(mats), encoding="utf-8")
        return folder

    build.calls = calls
    return build


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    monkeypatch.setattr(me, "DATA_DIR", tmp_path)
    return tmp_path


def test_sign_shapes_in_the_level_are_counted(data_root):
    z = _zip(data_root / "lvl.zip", ["give_way_602", "give_way_602", "speed_30"])
    assert me.uk_sign_shapes(z) == {"uk_sign_give_way_602_cubewood.dae": 2, "uk_sign_speed_30_cubewood.dae": 1}


def test_signs_are_shipped_beside_the_level(data_root):
    z = _zip(data_root / "lvl.zip", ["give_way_602", "speed_30"])
    build = _fake_builder(["give_way_602", "speed_30", "stop_601_1"])
    result = me.add_uk_signs(z, data_root / "build", builder=build)
    assert build.calls == [LEVEL]
    with zipfile.ZipFile(z) as zz:
        names = zz.namelist()
        assert PREFIX + "main.materials.json" in names and PREFIX + "uk_sign_give_way_602_cubewood.dae" in names
        assert len(names) == len(set(names))
    me.add_uk_signs(z, data_root / "build", builder=build)
    with zipfile.ZipFile(z) as zz:
        assert len(zz.namelist()) == len(set(zz.namelist()))
    assert result


def test_a_level_without_uk_signs_is_left_alone(data_root):
    z = _zip(data_root / "lvl.zip", [])
    before = z.read_bytes()
    build = _fake_builder([])
    assert me.add_uk_signs(z, data_root / "build", builder=build) is None
    assert build.calls == [] and z.read_bytes() == before


def test_a_used_shape_the_generator_lacks_fails(data_root):
    z = _zip(data_root / "lvl.zip", ["give_way_602", "speed_30"])
    with pytest.raises(me.GuardError, match="speed_30"):
        me.add_uk_signs(z, data_root / "build", builder=_fake_builder(["give_way_602", "speed_30"], drop="speed_30"))


def test_a_material_the_json_lacks_fails(data_root):
    z = _zip(data_root / "lvl.zip", ["give_way_602"])
    with pytest.raises(me.GuardError, match="nope"):
        me.add_uk_signs(z, data_root / "build", builder=_fake_builder(["give_way_602"], bad_material=True))


def test_build_folder_must_be_under_the_data_root(tmp_path, monkeypatch):
    monkeypatch.setattr(me, "DATA_DIR", tmp_path / "data")
    z = _zip(tmp_path / "lvl.zip", ["give_way_602"])
    with pytest.raises(me.GuardError, match="not under"):
        me.add_uk_signs(z, tmp_path / "elsewhere", builder=_fake_builder(["give_way_602"]))
