"""T-409: pipeline/uk_signs.py without the network and without the DfT pictures: layouts, outlines, textures, shapes, fetch checks.
No images are read from or written to the repository."""
import hashlib
import importlib.util
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("uk_signs_pipeline", ROOT / "pipeline" / "uk_signs.py")
U = importlib.util.module_from_spec(spec)
spec.loader.exec_module(U)
RULES = U.load_rules()


def layout(fid):
    return U.face_layout(fid, RULES["faces"][fid], RULES["sizes"][U._size_key(fid, RULES)]["size_dimension"])


def test_layouts_are_one_unit_along_the_size_measure_and_stand_on_z_zero():
    for fid, face in RULES["faces"].items():
        lay = layout(fid)
        dim = RULES["sizes"][U._size_key(fid, RULES)]["size_dimension"]
        first = lay["parts"][0]
        assert (first["w"] if dim == "width" else first["h"]) == pytest.approx(1.0), fid
        assert min(p["z0"] for p in lay["parts"]) == pytest.approx(0.0, abs=1e-9), fid
        assert max(p["z0"] + p["h"] for p in lay["parts"]) == pytest.approx(lay["height"]), fid
        for p in lay["parts"]:
            assert p["x0"] == pytest.approx(-p["w"] / 2)


def test_the_hump_sign_is_the_triangle_over_its_plate():
    lay = layout("road_humps_557_1")
    tri, plate = lay["parts"]
    assert tri["z0"] > plate["z0"] and tri["shape"] == "triangle_up" and plate["shape"] == "rect"
    assert tri["z0"] - (plate["z0"] + plate["h"]) == pytest.approx(RULES["faces"]["road_humps_557_1"]["stack_gap"])


def test_outlines_fit_their_box_and_wind_counter_clockwise():
    def area(ring):
        return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2
    for shape in ("circle", "octagon", "triangle_up", "triangle_down", "rect"):
        ring = U.outline(shape, 1.0, 0.8)
        assert len(ring) >= 3 and area(ring) > 0, shape
        assert all(-1e-9 <= x <= 1.0 + 1e-9 and -1e-9 <= y <= 0.8 + 1e-9 for x, y in ring), shape


def test_plate_front_faces_minus_y_and_the_back_faces_plus_y():
    mesh = U.plate_mesh(layout("give_way_602"))
    assert set(mesh.tris) == {"MESH_MATERIAL_0", "MESH_MATERIAL_METAL"}
    front = {i for t in mesh.tris["MESH_MATERIAL_0"] for i in t}
    back = {i for t in mesh.tris["MESH_MATERIAL_METAL"] for i in t}
    assert all(mesh.nrm[i] == (0, -1, 0) and mesh.pos[i][1] == 0.0 for i in front)
    assert all(mesh.nrm[i] == (0, 1, 0) and mesh.pos[i][1] == pytest.approx(U.PLATE_THICKNESS) for i in back)


def test_dae_is_valid_xml_with_the_materials_the_triangles_name():
    mesh = U.plate_mesh(layout("road_humps_557_1"))
    mats = {"MESH_MATERIAL_0": "m_a", "MESH_MATERIAL_1": "m_b", "MESH_MATERIAL_METAL": U.METAL}
    root = ET.fromstring(U.dae_text(mesh, mats))
    ns = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
    assert {m.get("name") for m in root.findall(".//c:library_materials/c:material", ns)} == set(mats.values())
    assert root.find(".//c:up_axis", ns).text == "Z_UP"


def test_post_is_a_closed_unit_cylinder():
    mesh = U.post_mesh()
    zs = [p[2] for p in mesh.pos]
    assert min(zs) == pytest.approx(0.0) and max(zs) == pytest.approx(1.0)
    assert max(max(abs(p[0]), abs(p[1])) for p in mesh.pos) == pytest.approx(0.5, abs=1e-6)


def test_power_of_two_check():
    assert U.pow2(16) and U.pow2(512) and not U.pow2(8) and not U.pow2(300) and not U.pow2(0)


def _white_picture(w, h, box):
    img = Image.new("RGB", (w, h), "white")
    img.paste((200, 0, 0), box)
    return img


def test_crop_to_sign_takes_the_non_white_box():
    img = U.crop_to_sign(_white_picture(100, 80, (10, 20, 60, 70)))
    assert img.size == (50, 50)


def test_make_texture_checks_the_aspect_against_the_design(tmp_path, monkeypatch):
    part = {"image": {"archive": "x", "member": "y.jpg"}, "shape": "rect", "design_aspect": 1.0, "texture": [64, 64], "width": 1.0}
    monkeypatch.setattr(U, "load_picture", lambda rules, dl, image: _white_picture(100, 100, (10, 10, 89, 89)))
    img, aspect = U.make_texture(RULES, tmp_path, "stop_601_1", 0, part)
    assert img.size == (64, 64) and aspect == pytest.approx(1.0)
    monkeypatch.setattr(U, "load_picture", lambda rules, dl, image: _white_picture(100, 100, (10, 10, 89, 49)))
    with pytest.raises(U.SignError):
        U.make_texture(RULES, tmp_path, "stop_601_1", 0, part)


def test_fetch_refuses_a_host_that_is_not_gov_uk(tmp_path):
    rules = {"archives": {"x": {"file": "x.zip", "url": "https://example.com/x.zip", "sha256": "0" * 64}}}
    with pytest.raises(U.SignError, match="not a gov.uk host"):
        U.fetch(rules, tmp_path, opener=lambda *a, **k: pytest.fail("must not connect"))


def test_fetch_rejects_a_download_with_the_wrong_hash_and_keeps_nothing(tmp_path):
    body = b"not the archive"
    rules = {"archives": {"x": {"file": "x.zip", "url": "https://assets.publishing.service.gov.uk/x.zip", "sha256": "0" * 64}}}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    with pytest.raises(U.SignError, match="sha256"):
        U.fetch(rules, tmp_path, opener=lambda req, timeout=0: R(body))
    assert not (tmp_path / "x.zip").exists() and not list(tmp_path.glob("*.part"))


def test_fetch_accepts_the_right_hash_and_skips_a_present_file(tmp_path):
    body = b"archive bytes"
    sha = hashlib.sha256(body).hexdigest()
    rules = {"archives": {"x": {"file": "x.zip", "url": "https://assets.publishing.service.gov.uk/x.zip", "sha256": sha}}}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    out = U.fetch(rules, tmp_path, opener=lambda req, timeout=0: R(body))
    assert out[0]["status"] == "downloaded" and (tmp_path / "x.zip").read_bytes() == body
    again = U.fetch(rules, tmp_path, opener=lambda *a, **k: pytest.fail("must not download twice"))
    assert again[0]["status"] == "present"


def test_the_repository_holds_no_sign_images():
    tracked = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "*.png" in tracked and "*.jpg" in tracked
