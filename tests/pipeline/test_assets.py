"""Asset licence register (T-414). Offline: temporary folders and the repo's manifests; never downloads.

    uv run --no-project --python 3.12 --with pytest python -m pytest tests/pipeline/test_assets.py -q
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
import assets as am  # noqa: E402
import credits as cr  # noqa: E402

GOOD = {
    "id": "x_brick", "name": "Brick", "source": "Example", "page": "https://example.org/a/brick",
    "author": "A. Maker", "licence": "CC0-1.0", "licence_page": "https://example.org/license",
    "licence_checked": "2026-12-14", "credit": "Brick by A. Maker, Example, CC0 1.0", "in_level": False,
    "files": [{"role": "color", "file": "brick_diff.jpg", "url": "https://example.org/brick_diff.jpg",
               "size_bytes": 5, "sha256": "0" * 64}],
}


def manifest(*assets, store="H:/BelfastData/assets"):
    return {"version": 1, "store": store, "assets": [copy.deepcopy(a) for a in assets]}


def test_repo_manifest_passes_schema_and_licence_rules():
    m = am.load_manifest(am.MANIFEST_PATH)
    assert m["assets"], "no assets in data/assets/manifest.json"
    assert am.check_schema_and_licences(m) == []
    for a in m["assets"]:
        assert a["licence"] in am.ALLOWED_LICENCES
        assert a["credit"].strip()


def test_repo_tracks_no_asset_file():
    assert am.check_git(am.load_manifest(am.MANIFEST_PATH), am.tracked_files()) == []


def test_good_entry_passes():
    assert am.check_schema_and_licences(manifest(GOOD)) == []


@pytest.mark.parametrize("licence", ["CC-BY-NC-4.0", "CC-BY-ND-4.0", "CC-BY-SA-4.0", "Royalty free", "MIT"])
def test_licences_outside_the_list_fail(licence):
    a = dict(GOOD, licence=licence)
    assert any(f.startswith("licence:") for f in am.check_schema_and_licences(manifest(a)))


def test_refused_terms_in_a_note_fail():
    a = dict(GOOD, licence_note="Free for personal use, NonCommercial only")
    assert any("refused term" in f for f in am.check_schema_and_licences(manifest(a)))


def test_cc_by_credit_must_name_author_and_licence():
    a = dict(GOOD, licence="CC-BY-4.0", credit="Brick from Example")
    assert any(f.startswith("credit:") for f in am.check_schema_and_licences(manifest(a)))
    a["credit"] = "Brick by A. Maker, Example, CC BY 4.0"
    assert am.check_schema_and_licences(manifest(a)) == []


def test_missing_credit_hash_and_duplicate_id_fail():
    a = dict(GOOD, credit="")
    b = copy.deepcopy(GOOD)
    b["files"][0]["sha256"] = None
    found = am.check_schema_and_licences(manifest(a, b))
    assert any("missing credit" in f for f in found)
    assert any("no sha256" in f for f in found)
    assert any("duplicate id" in f for f in found)


def test_git_rules(tmp_path):
    m = manifest(GOOD)
    found = am.check_git(m, ["data/assets/manifest.json", "data/assets/brick.png", "mod/x/brick_diff.jpg"], tmp_path)
    assert any("only *.json" in f for f in found)
    assert any("name of a manifest file" in f for f in found)
    inside = manifest(GOOD, store=str(tmp_path / "assets"))
    assert any("inside the repository" in f for f in am.check_git(inside, [], tmp_path))


def test_git_rule_catches_a_renamed_copy(tmp_path):
    data = b"hello"
    a = copy.deepcopy(GOOD)
    a["files"][0]["sha256"] = hashlib.sha256(data).hexdigest()
    (tmp_path / "renamed.jpg").write_bytes(data)
    assert any("SHA-256" in f for f in am.check_git(manifest(a), ["renamed.jpg"], tmp_path))


def test_local_check_and_pin_without_download(tmp_path):
    store = tmp_path / "store"
    (store / "x_brick").mkdir(parents=True)
    (store / "x_brick" / "brick_diff.jpg").write_bytes(b"bytes")
    a = copy.deepcopy(GOOD)
    a["files"][0]["sha256"] = None
    a["files"][0]["md5"] = hashlib.md5(b"bytes").hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest(a, store=str(store))), encoding="utf-8")
    with pytest.raises(am.AssetError, match="fetch --pin"):
        am.fetch(path, log=lambda *_: None)
    assert am.fetch(path, pin=True, log=lambda *_: None) == 0
    pinned = am.load_manifest(path)
    assert pinned["assets"][0]["files"][0]["sha256"] == hashlib.sha256(b"bytes").hexdigest()
    assert am.check_local(pinned) == []
    (store / "x_brick" / "brick_diff.jpg").write_bytes(b"other")
    assert am.check_local(pinned)
    with pytest.raises(am.AssetError, match="md5"):
        am.fetch(path, log=lambda *_: None)


def test_stock_list_is_well_formed():
    stock = json.loads(am.STOCK_PATH.read_text(encoding="utf-8"))
    paths = am.stock_paths(stock)
    assert paths and len(paths) == len(set(p.lower() for p in paths))
    for item in stock["items"]:
        assert item["path"].startswith("/") and item["scope"] in ("common", "level") and item["kind"]
        assert item["scope"] == ("level" if item["path"].lower().startswith("/levels/") else "common")


def test_credits_list_all_assets_but_level_only_used_ones(tmp_path):
    a, b = copy.deepcopy(GOOD), copy.deepcopy(GOOD)
    b.update(id="x_roof", credit="Roof by B. Maker, Example, CC0 1.0", in_level=True)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest(a, b)), encoding="utf-8")
    sources = cr.load_sources(cr.SOURCES_DIR, path)
    block = cr.render_block(sources)
    assert GOOD["credit"] in block and b["credit"] in block
    level = cr.level_credit_text(sources)
    assert b["credit"] in level and GOOD["credit"] not in level


def test_asset_without_credit_stops_credits(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest(dict(GOOD, credit=""))), encoding="utf-8")
    with pytest.raises(cr.ManifestError, match="x_brick"):
        cr.load_sources(cr.SOURCES_DIR, path)


def test_repo_credits_include_every_asset():
    lines = {s["id"]: s["lines"] for s in cr.load_sources(cr.SOURCES_DIR)}
    m = am.load_manifest(am.MANIFEST_PATH)
    assert set(lines["assets"]) == {a["credit"] for a in m["assets"]}
