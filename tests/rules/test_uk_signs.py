"""T-409: rules/uk_signs.yaml names its sources, and the table MapNG patch 0018 carries (services/ukRoadSigns.js) agrees with it.
No network, no MapNG run, no game."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "rules" / "uk_signs.yaml"
GOV_HOSTS = {"assets.publishing.service.gov.uk", "www.gov.uk", "www.legislation.gov.uk"}
MUST_HAVE = {"stop_601_1", "give_way_602", "no_entry_616", "one_way_652", "roundabout_510"}


@pytest.fixture(scope="module")
def doc():
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def test_every_source_is_a_gov_uk_page_and_the_crown_copyright_terms_are_recorded(doc):
    for key, src in doc["sources"].items():
        assert re.match(r"https://([^/]+)/", src["url"]).group(1) in GOV_HOSTS, key
    credit = doc["sources"]["dft_images"]["credit"]
    assert "Crown copyright" in credit and "Department for Transport" in credit and "gov.uk" in credit
    assert "Crown copyright" in doc["sources"]["dft_images"]["terms"]


def test_every_archive_is_a_pinned_gov_uk_download(doc):
    for key, a in doc["archives"].items():
        assert a["url"].startswith("https://assets.publishing.service.gov.uk/"), key
        assert re.fullmatch(r"[0-9a-f]{64}", a["sha256"]), key


def test_every_face_names_its_diagram_its_picture_and_its_sources(doc):
    assert MUST_HAVE <= set(doc["faces"])
    for fid, face in doc["faces"].items():
        assert face["diagram_gb"] and face["meaning"], fid
        assert face["diagram_ni"] in {"same", "differs", "partial", "unverified"}, fid
        assert face["sources"], fid
        for s in face["sources"]:
            assert s["doc"] in doc["sources"] and s["ref"], fid
        parts = face.get("parts") or [face]
        for p in parts:
            assert p["image"]["archive"] in doc["archives"], fid
            assert p["image"]["member"].endswith(".jpg"), fid
            w, h = p["texture"]
            assert w >= 16 and h >= 16 and w & (w - 1) == 0 and h & (h - 1) == 0, f"{fid}: texture not a power of two"
            assert p["shape"] in {"circle", "octagon", "triangle_up", "triangle_down", "rect"}, fid


def test_no_face_is_an_italian_or_km_h_sign(doc):
    # speed faces are the mph roundels; the dropped list names what has no UK face
    assert {"priority_road", "chevronLeft", "chevronRight"} <= set(doc["dropped"])
    for fid in doc["faces"]:
        assert "kmh" not in fid and "km_h" not in fid


def test_every_mapped_kind_points_at_a_face(doc):
    for kind, target in doc["map"].items():
        for face in (target.values() if isinstance(target, dict) else [target]):
            assert face in doc["faces"], f"{kind} -> {face}"
    assert not set(doc["map"]) & set(doc["dropped"])


def test_every_size_band_list_is_sorted_and_sourced(doc):
    for key, s in doc["sizes"].items():
        ups = [b[0] for b in s["bands"]]
        assert ups == sorted(ups) and s["bands"][-1][0] >= 999, key
        assert s["source"]["doc"] in doc["sources"] and s["source"]["ref"], key
    assert doc["mounting"]["source"]["ref"]


# ---------------------------------------------------------------- MapNG patch 0018's table against the YAML

def _patched_file(name: str) -> str:
    patches = sorted((ROOT / "patches" / "mapng").glob("0018-*.patch"))
    assert patches, "patch 0018 (UK road signs) is missing from patches/mapng"
    lines = patches[0].read_text(encoding="utf-8").splitlines()
    start = lines.index(f"+++ b/{name}")
    hunk = re.match(r"@@ -0,0 \+1,(\d+) @@", lines[start + 1])
    assert hunk, f"{name} is not a new file in {patches[0].name}"
    return "\n".join(ln[1:] for ln in lines[start + 2: start + 2 + int(hunk.group(1))])


@pytest.fixture(scope="module")
def js():
    return _patched_file("services/ukRoadSigns.js")


def test_js_faces_match_the_yaml_faces_and_size_keys(doc, js):
    rows = dict(re.findall(r"^\s+(\w+): \{ sizeKey: '(\w+)', hn: [\d.]+ \},$", js, re.M))
    assert set(rows) == set(doc["faces"])
    kind_key = {"curve": "warning", "bump": "warning", "roundabout": "warning"}
    for fid, face in doc["faces"].items():
        assert rows[fid] == kind_key.get(face["kind"], face["kind"]), fid


def test_js_plate_heights_match_the_yaml_layout(doc, js):
    import importlib.util
    spec = importlib.util.spec_from_file_location("uk_signs_pipeline", ROOT / "pipeline" / "uk_signs.py")
    U = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(U)
    rows = {k: float(v) for k, v in re.findall(r"^\s+(\w+): \{ sizeKey: '\w+', hn: ([\d.]+) \},$", js, re.M)}
    for fid, face in doc["faces"].items():
        key = U._size_key(fid, doc)
        layout = U.face_layout(fid, face, doc["sizes"][key]["size_dimension"])
        assert rows[fid] == pytest.approx(layout["height"], abs=5e-4), fid


def test_js_size_bands_match_the_yaml(doc, js):
    block = js[js.index("export const UK_SIZE_BANDS"):]
    block = block[:block.index("});")]
    for key, body in re.findall(r"^\s+(\w+): (\[\[.*\]\]),$", block, re.M):
        bands = [[int(a), int(b)] for a, b in re.findall(r"\[(\d+), (\d+)\]", body)]
        assert bands == doc["sizes"][key]["bands"], key
    assert {k for k, _ in re.findall(r"^\s+(\w+): (\[\[.*\]\]),$", block, re.M)} == set(doc["sizes"])


def test_js_mounting_and_kind_map_match_the_yaml(doc, js):
    m = doc["mounting"]
    assert f"builtUp: {m['lower_edge_m']['built_up']}" in js and f"openRoad: {m['lower_edge_m']['open_road']}" in js
    assert f"UK_BUILT_UP_MAX_MPH = {m['built_up_max_mph']}" in js
    assert f"diameter: {m['post_diameter_m']}" in js and f"embed: {m['post_embed_m']}" in js
    for kind, target in doc["map"].items():
        if isinstance(target, dict):
            for v, face in target.items():
                assert f"{v}: '{face}'" in js, (kind, v)
        else:
            assert re.search(rf"^\s+{kind}: '{target}',$", js, re.M), kind
