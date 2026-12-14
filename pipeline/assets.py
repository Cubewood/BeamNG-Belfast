#!/usr/bin/env python3
"""Asset licence register (T-414): fetch, pin and check the third-party assets in data/assets/manifest.json.

    uv run --no-project --python 3.12 --with requests python pipeline/assets.py fetch --pin
        # downloads every file into H:/BelfastData/assets/<id>/, checks the source's MD5 where it gives one,
        # and writes size and SHA-256 into the manifest for files that have none yet
    uv run --no-project --python 3.12 python pipeline/assets.py check [--no-local] [--stock]
        # the T-414 Done-when check (rules below); --stock also finds every stock.json path in the game's zips
    uv run --no-project --python 3.12 python pipeline/assets.py list

check rules (each failure is one line, exit 1):
  schema    every asset has id (unique), name, source, page, author, licence, licence_page, licence_checked,
            credit and at least one file with url, file, size_bytes and a 64-hex sha256
  licence   licence is CC0-1.0, CC-BY-3.0 or CC-BY-4.0; no licence text mentions NC, ND, NoDerivatives,
            NonCommercial, royalty free or no redistribution
  credit    every asset has a credit line; a CC-BY credit names the author and the licence
  local     every file is in the store with the manifest's size and SHA-256 (skip with --no-local)
  git       no file of the store is tracked: nothing under data/assets/ but *.json, no tracked file with a
            manifest file's name or SHA-256, and the store is not inside the repository
  stock     (--stock) every path in data/assets/stock.json is in the game's content zips (read only)

The manifest is written by hand (one entry per asset, sha256 null) and pinned by `fetch --pin`. A pinned file
that later downloads with another hash is an error, never a silent re-pin.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "data" / "assets" / "manifest.json"
STOCK_PATH = ROOT / "data" / "assets" / "stock.json"
GAME_CONTENT = Path("H:/SteamLibrary/steamapps/common/BeamNG.drive/content")
USER_AGENT = "BeamNGBelfast-assets/1.0 (one download per CC0 asset; see docs/asset-survey.md)"

ALLOWED_LICENCES = {"CC0-1.0", "CC-BY-3.0", "CC-BY-4.0"}
BAD_LICENCE_TEXT = re.compile(r"(?i)\b(NC|ND)\b|non-?commercial|no-?deriv|royalty[- ]free|no redistribution")
ASSET_EXTS = {".jpg", ".jpeg", ".png", ".dds", ".tga", ".exr", ".hdr", ".glb", ".gltf", ".fbx", ".obj",
              ".blend", ".dae", ".cdae", ".zip", ".sbsar", ".mtl"}
REQUIRED = ("id", "name", "source", "page", "author", "licence", "licence_page", "licence_checked", "credit")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class AssetError(RuntimeError):
    pass


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssetError(f"{path}: cannot read manifest ({exc})") from exc


def save_manifest(manifest: dict, path: Path = MANIFEST_PATH) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def store_dir(manifest: dict) -> Path:
    return Path(manifest.get("store") or "H:/BelfastData/assets")


def file_hashes(path: Path) -> tuple[str, str, int]:
    sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            sha.update(block)
            md5.update(block)
            size += len(block)
    return sha.hexdigest(), md5.hexdigest(), size


def credit_lines(manifest: dict, used_only: bool = False) -> list[str]:
    """One credit line per asset, in manifest order. used_only: only assets with in_level true."""
    return [a["credit"] for a in manifest.get("assets", [])
            if isinstance(a, dict) and a.get("credit") and (a.get("in_level") or not used_only)]


# ---------------------------------------------------------------- fetch

def fetch(manifest_path: Path = MANIFEST_PATH, ids: list[str] | None = None, pin: bool = False,
          force: bool = False, log=print) -> int:
    """Download missing files, verify them, and pin size and SHA-256 when asked. Returns files downloaded."""
    manifest = load_manifest(manifest_path)
    store = store_dir(manifest)
    changed, got = False, 0
    for asset in manifest["assets"]:
        if ids and asset["id"] not in ids:
            continue
        for rec in asset["files"]:
            dest = store / asset["id"] / rec["file"]
            if force or not dest.exists():
                import requests  # only when something is downloaded, so check and tests need no requests
                dest.parent.mkdir(parents=True, exist_ok=True)
                part = dest.with_name(dest.name + ".part")
                with requests.get(rec["url"], headers={"User-Agent": USER_AGENT}, stream=True, timeout=120) as r:
                    if not r.ok:
                        raise AssetError(f"{rec['url']}: HTTP {r.status_code} {r.reason}")
                    with open(part, "wb") as f:
                        for block in r.iter_content(1 << 20):
                            f.write(block)
                part.replace(dest)
                got += 1
                log(f"fetched {asset['id']}/{rec['file']}")
            sha, md5, size = file_hashes(dest)
            if rec.get("md5") and rec["md5"] != md5:
                raise AssetError(f"{dest}: md5 {md5} != source's {rec['md5']}")
            if rec.get("sha256"):
                if rec["sha256"] != sha:
                    raise AssetError(f"{dest}: sha256 {sha} != manifest {rec['sha256']} (not re-pinned)")
            elif pin:
                rec["sha256"], rec["size_bytes"] = sha, size
                changed = True
                log(f"pinned {asset['id']}/{rec['file']} {size} bytes {sha[:12]}")
            else:
                raise AssetError(f"{asset['id']}/{rec['file']} has no sha256; run fetch --pin")
    if changed:
        save_manifest(manifest, manifest_path)
        log(f"wrote {manifest_path}")
    return got


# ---------------------------------------------------------------- check

def check_schema_and_licences(manifest: dict) -> list[str]:
    out, seen = [], set()
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets:
        return ["schema: manifest has no assets list"]
    for i, a in enumerate(assets):
        aid = a.get("id", f"#{i}") if isinstance(a, dict) else f"#{i}"
        if not isinstance(a, dict):
            out.append(f"schema: {aid}: not an object")
            continue
        for key in REQUIRED:
            if not isinstance(a.get(key), str) or not a[key].strip():
                out.append(f"schema: {aid}: missing {key}")
        if aid in seen:
            out.append(f"schema: {aid}: duplicate id")
        seen.add(aid)
        for key in ("page", "licence_page"):
            if isinstance(a.get(key), str) and not a[key].startswith("https://"):
                out.append(f"schema: {aid}: {key} is not an https URL")
        files = a.get("files")
        if not isinstance(files, list) or not files:
            out.append(f"schema: {aid}: no files")
            files = []
        for rec in files:
            name = rec.get("file", "?") if isinstance(rec, dict) else "?"
            if not isinstance(rec, dict) or not all(rec.get(k) for k in ("url", "file", "size_bytes")):
                out.append(f"schema: {aid}/{name}: file needs url, file and size_bytes")
                continue
            if not SHA256_RE.match(str(rec.get("sha256") or "")):
                out.append(f"schema: {aid}/{name}: no sha256 (run fetch --pin)")
            if not str(rec["url"]).startswith("https://"):
                out.append(f"schema: {aid}/{name}: url is not https")
        lic = a.get("licence", "")
        if lic not in ALLOWED_LICENCES:
            out.append(f"licence: {aid}: {lic!r} is not one of {', '.join(sorted(ALLOWED_LICENCES))}")
        for key in ("licence", "licence_note", "credit"):
            if isinstance(a.get(key), str) and BAD_LICENCE_TEXT.search(a[key]):
                out.append(f"licence: {aid}: {key} mentions a refused term ({BAD_LICENCE_TEXT.search(a[key]).group(0)})")
        credit = a.get("credit") or ""
        if not credit.strip():
            out.append(f"credit: {aid}: no credit line")
        elif lic.startswith("CC-BY"):
            if a.get("author", "") not in credit or "CC BY" not in credit:
                out.append(f"credit: {aid}: a CC-BY credit must name the author and 'CC BY'")
    return out


def check_local(manifest: dict) -> list[str]:
    out = []
    store = store_dir(manifest)
    for a in manifest.get("assets", []):
        for rec in a.get("files", []):
            p = store / a["id"] / rec["file"]
            if not p.is_file():
                out.append(f"local: {a['id']}/{rec['file']}: not in {store}")
                continue
            sha, _md5, size = file_hashes(p)
            if sha != rec.get("sha256") or size != rec.get("size_bytes"):
                out.append(f"local: {a['id']}/{rec['file']}: {size} bytes {sha[:12]} != manifest "
                           f"{rec.get('size_bytes')} bytes {str(rec.get('sha256'))[:12]}")
    return out


def tracked_files(root: Path = ROOT) -> list[str]:
    r = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
    return [p for p in r.stdout.decode("utf-8", "replace").split("\0") if p]


def check_git(manifest: dict, tracked: list[str], root: Path = ROOT) -> list[str]:
    out = []
    names = {rec["file"].lower() for a in manifest.get("assets", []) for rec in a.get("files", [])}
    hashes = {rec.get("sha256") for a in manifest.get("assets", []) for rec in a.get("files", [])} - {None}
    for rel in tracked:
        p = Path(rel)
        if rel.startswith("data/assets/") and p.suffix.lower() != ".json":
            out.append(f"git: {rel}: only *.json may be tracked under data/assets/")
        if p.name.lower() in names:
            out.append(f"git: {rel}: has the name of a manifest file")
        elif p.suffix.lower() in ASSET_EXTS and (root / rel).is_file():
            if file_hashes(root / rel)[0] in hashes:
                out.append(f"git: {rel}: has the SHA-256 of a manifest file")
    store = store_dir(manifest).resolve()
    if store == root.resolve() or root.resolve() in store.parents:
        out.append(f"git: store {store} is inside the repository")
    return out


def stock_paths(stock: dict) -> list[str]:
    paths = []
    for item in stock.get("items", []):
        paths.append(item["path"])
    for item in stock.get("textures", []):
        paths.append(item["path"])
    return paths


def check_stock(stock_path: Path = STOCK_PATH, content: Path = GAME_CONTENT) -> list[str]:
    """Every stock path exists in some content zip. Reads the game folder only."""
    try:
        stock = json.loads(stock_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"stock: cannot read {stock_path} ({exc})"]
    if not content.is_dir():
        return [f"stock: game content not found at {content}"]
    names: set[str] = set()
    for z in sorted(content.rglob("*.zip")):
        try:
            with zipfile.ZipFile(z) as zf:
                names.update(n.lower().rstrip("/") for n in zf.namelist())
        except zipfile.BadZipFile:
            continue
    out = []
    for path in stock_paths(stock):
        key = path.lstrip("/").lower().rstrip("/")
        if key not in names and not any(n.startswith(key + "/") for n in names):
            out.append(f"stock: {path}: not in any zip under {content}")
    return out


def check(manifest_path: Path = MANIFEST_PATH, local: bool = True, stock: bool = False) -> list[str]:
    manifest = load_manifest(manifest_path)
    findings = check_schema_and_licences(manifest)
    if local:
        findings += check_local(manifest)
    findings += check_git(manifest, tracked_files())
    if stock:
        findings += check_stock()
    return findings


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--id", action="append", dest="ids")
    f.add_argument("--pin", action="store_true", help="write size and sha256 for files that have none")
    f.add_argument("--force", action="store_true", help="download again even if the file is there")
    c = sub.add_parser("check")
    c.add_argument("--no-local", action="store_true", help="skip the store (CI, other PCs)")
    c.add_argument("--stock", action="store_true", help="also find the stock.json paths in the game's zips")
    sub.add_parser("list")
    ap.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "fetch":
            n = fetch(args.manifest, args.ids, args.pin, args.force)
            print(f"{n} file(s) downloaded")
            return 0
        if args.cmd == "list":
            m = load_manifest(args.manifest)
            for a in m["assets"]:
                print(f"{a['id']}: {a['licence']}, {a['author']}, {len(a['files'])} file(s), for {','.join(a.get('for', []))}")
            return 0
        findings = check(args.manifest, local=not args.no_local, stock=args.stock)
    except AssetError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    m = load_manifest(args.manifest)
    n_files = sum(len(a["files"]) for a in m["assets"])
    for line in findings:
        print(line)
    print(f"{'FAIL' if findings else 'PASS'}: {len(m['assets'])} assets, {n_files} files, {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
