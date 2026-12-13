#!/usr/bin/env python3
"""UK road sign shapes, textures and materials for the level (T-409).

    uv run --no-project --python 3.12 --with pillow --with numpy --with pyyaml python pipeline/uk_signs.py fetch
    uv run --no-project --python 3.12 --with pillow --with numpy --with pyyaml python pipeline/uk_signs.py build --out DIR --level belfast_slice

`fetch` downloads the Department for Transport's traffic sign image archives (rules/uk_signs.yaml `archives`;
gov.uk hosts only, hash checked) into H:\\BelfastData\\signs\\dl. `build` cuts each face out of its picture,
resizes it to a power of two and writes, under DIR/uk_signs_cubewood/:

    uk_sign_<face>_cubewood.dae          a plate cut to the sign's outline, face toward local -Y, lower edge at z 0,
                                         1 m along the measure the Traffic Signs Manual sizes it by (scaled in the level)
    uk_sign_<face>_cubewood.color.png    the face (a second part, `_p1`, for a face made of two pictures)
    uk_sign_post_cubewood.dae            a unit post (radius 0.5, height 1; scaled to 76 mm in the level)
    main.materials.json                  one material per picture and one for the metal back and post

The pictures, textures and shapes are build output; nothing here is committed (the repository is public, the DfT
images are Crown copyright and stay on this PC; their terms are in the credits).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
YAML_PATH = REPO / "rules" / "uk_signs.yaml"
DEFAULT_DL = Path("H:/BelfastData/signs/dl")
DEFAULT_LEVEL = "belfast_slice"
FOLDER = "uk_signs_cubewood"
SUFFIX = "cubewood"
ALLOWED_HOSTS = {"assets.publishing.service.gov.uk", "www.gov.uk"}
PLATE_THICKNESS = 0.012      # metres in the unit shape: the back plane sits this far behind the face
WHITE_BELOW = 235            # a pixel with any channel under this belongs to the sign (the picture's margin is white)
ASPECT_TOLERANCE = 0.04
CORNER = 0.035               # corner radius of a triangle or rectangle, as a share of the part's width
CIRCLE_SEGMENTS = 64
POST_SIDES = 12
METAL = "uk_sign_metal_cubewood"
METAL_COLOUR = [0.62, 0.64, 0.65, 1]
UUID_NS = uuid.UUID("5e0d4a52-7b0f-4f08-9a1d-0c9b6a409b19")


class SignError(RuntimeError):
    pass


# ------------------------------------------------------------------------------------------------- rules

def load_rules(path: Path = YAML_PATH) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def face_parts(face_id: str, face: dict) -> list[dict]:
    """The pictures a face is made of, top to bottom: [{image, shape, design_aspect, texture, width}]."""
    if "parts" in face:
        return [{"width": 1.0, **p} for p in face["parts"]]
    return [{"image": face["image"], "shape": face["shape"], "design_aspect": face["design_aspect"],
             "texture": face["texture"], "width": 1.0}]


def material_name(face_id: str, part: int = 0) -> str:
    return f"uk_sign_{face_id}_cubewood" if part == 0 else f"uk_sign_{face_id}_p{part}_cubewood"


def shape_file(face_id: str) -> str:
    return f"uk_sign_{face_id}_cubewood.dae"


def face_layout(face_id: str, face: dict, size_dimension: str | None = None) -> dict:
    """Where each part sits, in units of the size (the measure TSM sizes the sign by = 1).

    Returns {parts: [{x0, z0, w, h, shape, ...}], width, height}. The first part's width (size_dimension
    `width`) or height (`height`, `diameter`) is 1; the plate's centre is at x 0 and its lower edge at z 0."""
    parts = face_parts(face_id, face)
    dim = size_dimension or face["size_dimension"]
    a0 = parts[0]["design_aspect"]
    w0 = 1.0 if dim == "width" else 1.0 / a0
    gap = float(face.get("stack_gap", 0.0))
    widths = [w0 * p["width"] for p in parts]
    heights = [w * p["design_aspect"] for w, p in zip(widths, parts)]
    total = sum(heights) + gap * (len(parts) - 1)
    z = total
    placed = []
    for p, w, h in zip(parts, widths, heights):
        z -= h
        placed.append({**p, "x0": -w / 2, "z0": z, "w": w, "h": h})
        z -= gap
    return {"parts": placed, "width": max(widths), "height": total}


# ------------------------------------------------------------------------------------------------- fetch

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(rules: dict, dl: Path = DEFAULT_DL, opener=urllib.request.urlopen) -> list[dict]:
    """Download every archive that is missing or has a different hash. Returns a line per archive."""
    dl.mkdir(parents=True, exist_ok=True)
    out = []
    for key, a in rules["archives"].items():
        dest = dl / a["file"]
        host = urllib.parse.urlparse(a["url"]).hostname
        if host not in ALLOWED_HOSTS:
            raise SignError(f"{key}: host {host} is not a gov.uk host")
        if dest.is_file() and sha256_file(dest) == a["sha256"]:
            out.append({"archive": key, "file": str(dest), "status": "present", "sha256": a["sha256"]})
            continue
        tmp = dest.with_name(dest.name + ".part")
        req = urllib.request.Request(a["url"], headers={"User-Agent": "uk-sign-images-fetch/1.0"})
        with opener(req, timeout=120) as r, open(tmp, "wb") as f:
            f.write(r.read())
        got = sha256_file(tmp)
        if got != a["sha256"]:
            tmp.unlink(missing_ok=True)
            raise SignError(f"{key}: downloaded {a['url']} has sha256 {got}, expected {a['sha256']}")
        tmp.replace(dest)
        out.append({"archive": key, "file": str(dest), "status": "downloaded", "sha256": got})
    return out


# ------------------------------------------------------------------------------------------------- pictures

def load_picture(rules: dict, dl: Path, image: dict) -> Image.Image:
    a = rules["archives"][image["archive"]]
    path = dl / a["file"]
    if not path.is_file():
        raise SignError(f"{path} is missing: run `uk_signs.py fetch`")
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.split("/")[-1] == image["member"]]
        if len(names) != 1:
            raise SignError(f"{path}: {len(names)} entries named {image['member']}")
        return Image.open(io.BytesIO(z.read(names[0]))).convert("RGB")


def crop_to_sign(img: Image.Image) -> Image.Image:
    """Cut the picture to the box of everything that is not white margin."""
    a = np.asarray(img)
    mask = (a < WHITE_BELOW).any(axis=2)
    ys, xs = np.where(mask)
    if ys.size == 0:
        raise SignError("picture has no sign in it")
    return img.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def pow2(n: int) -> bool:
    return n >= 16 and (n & (n - 1)) == 0


def make_texture(rules: dict, dl: Path, face_id: str, part_index: int, part: dict) -> tuple[Image.Image, float]:
    """The part's picture cut and resized to its power-of-two texture. Returns (image, measured aspect)."""
    w, h = part["texture"]
    if not (pow2(w) and pow2(h)):
        raise SignError(f"{face_id}: texture {w}x{h} is not a power of two of at least 16")
    img = crop_to_sign(load_picture(rules, dl, part["image"]))
    aspect = img.height / img.width
    if abs(aspect - part["design_aspect"]) > ASPECT_TOLERANCE * part["design_aspect"]:
        raise SignError(f"{face_id}: picture {part['image']['member']} has height/width {aspect:.3f}, the rules say {part['design_aspect']}")
    return img.resize((w, h), Image.LANCZOS), aspect


# ------------------------------------------------------------------------------------------------- outlines

def _rounded(points: list[tuple[float, float]], radius: float, steps: int = 5) -> list[tuple[float, float]]:
    """A convex polygon with each corner cut back by `radius` and joined by a quadratic curve through the corner."""
    n = len(points)
    out = []
    for i in range(n):
        p = np.array(points[i])
        a = np.array(points[i - 1]) - p
        b = np.array(points[(i + 1) % n]) - p
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        cut = min(radius, la / 2, lb / 2)
        p0 = p + a / la * cut
        p1 = p + b / lb * cut
        for k in range(steps + 1):
            t = k / steps
            q = (1 - t) ** 2 * p0 + 2 * t * (1 - t) * p + t * t * p1
            out.append((float(q[0]), float(q[1])))
    return out


def outline(shape: str, w: float, h: float) -> list[tuple[float, float]]:
    """Counter-clockwise outline (x right, z up) of a w x h sign in a box from (0, 0) to (w, h)."""
    if shape == "circle":
        return [(w / 2 + w / 2 * math.cos(2 * math.pi * i / CIRCLE_SEGMENTS),
                 h / 2 + h / 2 * math.sin(2 * math.pi * i / CIRCLE_SEGMENTS)) for i in range(CIRCLE_SEGMENTS)]
    if shape == "octagon":
        t = math.tan(math.radians(22.5)) / 2
        return [(w, h * (0.5 - t)), (w, h * (0.5 + t)), (w * (0.5 + t), h), (w * (0.5 - t), h),
                (0, h * (0.5 + t)), (0, h * (0.5 - t)), (w * (0.5 - t), 0), (w * (0.5 + t), 0)]
    if shape == "triangle_up":
        return _rounded([(0, 0), (w, 0), (w / 2, h)], CORNER * w)
    if shape == "triangle_down":
        return _rounded([(w / 2, 0), (w, h), (0, h)], CORNER * w)
    if shape == "rect":
        return _rounded([(0, 0), (w, 0), (w, h), (0, h)], CORNER * w / 2, steps=3)
    raise SignError(f"unknown sign shape {shape}")


# ------------------------------------------------------------------------------------------------- shapes (COLLADA)

class Mesh:
    """Vertices, normals, uvs and one triangle list per material symbol."""

    def __init__(self):
        self.pos, self.nrm, self.uv = [], [], []
        self.tris: dict[str, list[tuple[int, int, int]]] = {}

    def vertex(self, p, n, uv) -> int:
        self.pos.append(p)
        self.nrm.append(n)
        self.uv.append(uv)
        return len(self.pos) - 1

    def tri(self, symbol: str, a: int, b: int, c: int) -> None:
        self.tris.setdefault(symbol, []).append((a, b, c))


def plate_mesh(layout: dict) -> Mesh:
    """Front (material MESH_MATERIAL_<part>, normal -Y) and back (MESH_MATERIAL_METAL, normal +Y) of every part."""
    m = Mesh()
    for k, part in enumerate(layout["parts"]):
        w, h = part["w"], part["h"]
        ring = outline(part["shape"], w, h)
        cx = sum(p[0] for p in ring) / len(ring)
        cz = sum(p[1] for p in ring) / len(ring)

        def at(p, y, n):
            return m.vertex((part["x0"] + p[0], y, part["z0"] + p[1]), n, (p[0] / w, p[1] / h))

        centre_f = at((cx, cz), 0.0, (0, -1, 0))
        front = [at(p, 0.0, (0, -1, 0)) for p in ring]
        centre_b = at((cx, cz), PLATE_THICKNESS, (0, 1, 0))
        back = [at(p, PLATE_THICKNESS, (0, 1, 0)) for p in ring]
        n = len(ring)
        for i in range(n):
            j = (i + 1) % n
            m.tri(f"MESH_MATERIAL_{k}", centre_f, front[i], front[j])      # counter-clockwise seen from -Y: normal -Y
            m.tri("MESH_MATERIAL_METAL", centre_b, back[j], back[i])      # the other way: normal +Y
    return m


def post_mesh() -> Mesh:
    m = Mesh()
    n = POST_SIDES
    ring = [(0.5 * math.cos(2 * math.pi * i / n), 0.5 * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = ring[i], ring[j]
        n0, n1 = (x0 * 2, y0 * 2, 0), (x1 * 2, y1 * 2, 0)
        a = m.vertex((x0, y0, 0), n0, (0, 0))
        b = m.vertex((x1, y1, 0), n1, (1, 0))
        c = m.vertex((x1, y1, 1), n1, (1, 1))
        d = m.vertex((x0, y0, 1), n0, (0, 1))
        m.tri("MESH_MATERIAL_METAL", a, b, c)
        m.tri("MESH_MATERIAL_METAL", a, c, d)
    top = m.vertex((0, 0, 1), (0, 0, 1), (0.5, 0.5))
    tv = [m.vertex((x, y, 1), (0, 0, 1), (0.5, 0.5)) for x, y in ring]
    for i in range(n):
        m.tri("MESH_MATERIAL_METAL", top, tv[i], tv[(i + 1) % n])
    return m


def _floats(values) -> str:
    return " ".join(f"{v:.6f}".rstrip("0").rstrip(".") or "0" for v in values)


def dae_text(mesh: Mesh, materials: dict[str, str], created: str = "2026-12-13T00:00:00Z") -> str:
    """COLLADA 1.4.1 in the layout of MapNG's own shapes (z up, base00 > start01 > node, MESH_MATERIAL_n symbols).
    `materials` maps each triangle symbol to its material name."""
    syms = sorted(mesh.tris, key=lambda s: (s.endswith("METAL"), s))
    ids = {s: f"Mat{i + 1}" for i, s in enumerate(syms)}
    n = len(mesh.pos)
    pos = [c for p in mesh.pos for c in p]
    nrm = [c for p in mesh.nrm for c in p]
    uv = [c for p in mesh.uv for c in p]
    effects = "".join(
        f'<effect id="{ids[s]}-effect"><profile_COMMON><technique sid="common"><phong><emission><color sid="emission">0 0 0 1</color></emission>'
        f'<diffuse><color sid="diffuse">1 1 1 1</color></diffuse><specular><color sid="specular">0 0 0 1</color></specular>'
        f'<shininess><float sid="shininess">0</float></shininess></phong></technique></profile_COMMON></effect>' for s in syms)
    mats = "".join(f'<material id="{ids[s]}" name="{materials[s]}"><instance_effect url="#{ids[s]}-effect" /></material>' for s in syms)
    tris = ""
    for s in syms:
        t = mesh.tris[s]
        tris += (f'<triangles material="{s}" count="{len(t)}"><input semantic="VERTEX" source="#Mesh1-vertices" offset="0" />'
                 f'<input semantic="NORMAL" source="#Mesh1-normal" offset="0" /><input semantic="TEXCOORD" source="#Mesh1-texcoord" offset="0" set="0" />'
                 f'<p>{" ".join(str(i) for tri in t for i in tri)}</p></triangles>')
    bind = "".join(
        f'<instance_material symbol="{s}" target="#{ids[s]}" ><bind_vertex_input semantic="TEXCOORD" input_semantic="TEXCOORD" input_set="0" /></instance_material>'
        for s in syms)
    ident = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="no" ?>'
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1"><asset><contributor><authoring_tool>pipeline/uk_signs.py</authoring_tool></contributor>'
        f'<created>{created}</created><modified>{created}</modified><up_axis>Z_UP</up_axis></asset><library_images></library_images>'
        f'<library_effects>{effects}</library_effects><library_materials>{mats}</library_materials>'
        '<library_geometries><geometry id="Mesh1"><mesh>'
        f'<source id="Mesh1-position"><float_array id="Mesh1-position-array" count="{3 * n}">{_floats(pos)}</float_array><technique_common><accessor source="#Mesh1-position-array" count="{n}" stride="3"><param name="X" type="float" /><param name="Y" type="float" /><param name="Z" type="float" /></accessor></technique_common></source>'
        '<vertices id="Mesh1-vertices"><input semantic="POSITION" source="#Mesh1-position" /></vertices>'
        f'<source id="Mesh1-normal"><float_array id="Mesh1-normal-array" count="{3 * n}">{_floats(nrm)}</float_array><technique_common><accessor source="#Mesh1-normal-array" count="{n}" stride="3"><param name="X" type="float" /><param name="Y" type="float" /><param name="Z" type="float" /></accessor></technique_common></source>'
        f'<source id="Mesh1-texcoord"><float_array id="Mesh1-texcoord-array" count="{2 * n}">{_floats(uv)}</float_array><technique_common><accessor source="#Mesh1-texcoord-array" count="{n}" stride="2"><param name="S" type="float" /><param name="T" type="float" /></accessor></technique_common></source>'
        f'{tris}</mesh></geometry></library_geometries>'
        f'<library_visual_scenes><visual_scene id="Scene" name="scene"><node id="base00" name="base00" type="NODE"><matrix sid="transform">{ident}</matrix>'
        f'<node id="start01" name="start01" type="NODE"><matrix sid="transform">{ident}</matrix>'
        f'<node id="sign" name="sign" type="NODE"><matrix sid="transform">{ident}</matrix>'
        f'<instance_geometry name="sign" url="#Mesh1"><bind_material><technique_common>{bind}</technique_common></bind_material></instance_geometry></node>'
        '</node></node></visual_scene></library_visual_scenes>'
        '<scene><instance_visual_scene url="#Scene" /></scene></COLLADA>')


# ------------------------------------------------------------------------------------------------- materials

def pid(name: str) -> str:
    return str(uuid.uuid5(UUID_NS, name))


def face_material(name: str, level: str, texture: str) -> dict:
    return {
        "name": name, "mapTo": name, "class": "Material", "persistentId": pid(name),
        "Stages": [{"baseColorMap": f"/levels/{level}/art/{FOLDER}/{texture}", "roughnessFactor": 0.55, "metallicFactor": 0.0}, {}, {}, {}],
        "castShadows": True, "doubleSided": False, "version": 1.5,
    }


def metal_material() -> dict:
    return {
        "name": METAL, "mapTo": METAL, "class": "Material", "persistentId": pid(METAL),
        "Stages": [{"baseColorFactor": METAL_COLOUR, "roughnessFactor": 0.5, "metallicFactor": 0.6}, {}, {}, {}],
        "castShadows": True, "doubleSided": False, "version": 1.5,
    }


# ------------------------------------------------------------------------------------------------- build

def build(rules: dict, out: Path, level: str = DEFAULT_LEVEL, dl: Path = DEFAULT_DL, only: set[str] | None = None) -> dict:
    """Write the folder `out/uk_signs_cubewood`. Returns the manifest (also written beside it)."""
    folder = Path(out) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    materials: dict[str, dict] = {METAL: metal_material()}
    manifest: dict = {"level": level, "folder": FOLDER, "faces": {}, "post": f"/levels/{level}/art/{FOLDER}/uk_sign_post_cubewood.dae"}
    for face_id, face in rules["faces"].items():
        if only and face_id not in only:
            continue
        layout = face_layout(face_id, face, rules["sizes"][_size_key(face_id, rules)]["size_dimension"])
        syms = {}
        textures = []
        for k, part in enumerate(layout["parts"]):
            img, aspect = make_texture(rules, dl, face_id, k, part)
            name = material_name(face_id, k)
            png = f"{name}.color.png"
            img.save(folder / png, optimize=True)
            materials[name] = face_material(name, level, png)
            syms[f"MESH_MATERIAL_{k}"] = name
            textures.append({"file": png, "size": list(part["texture"]), "picture": part["image"]["member"],
                             "archive": part["image"]["archive"], "measured_aspect": round(aspect, 4)})
        syms["MESH_MATERIAL_METAL"] = METAL
        (folder / shape_file(face_id)).write_text(dae_text(plate_mesh(layout), syms), encoding="utf-8", newline="\n")
        manifest["faces"][face_id] = {
            "shape": f"/levels/{level}/art/{FOLDER}/{shape_file(face_id)}", "kind": face["kind"],
            "diagram_gb": face["diagram_gb"], "meaning": face["meaning"], "textures": textures,
            "height_norm": round(layout["height"], 4), "width_norm": round(layout["width"], 4),
        }
    (folder / "uk_sign_post_cubewood.dae").write_text(dae_text(post_mesh(), {"MESH_MATERIAL_METAL": METAL}), encoding="utf-8", newline="\n")
    (folder / "main.materials.json").write_text(json.dumps(materials, indent=2) + "\n", encoding="utf-8", newline="\n")
    (Path(out) / "uk_signs_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


def _size_key(face_id: str, rules: dict) -> str:
    kind = rules["faces"][face_id]["kind"]
    return {"curve": "warning", "bump": "warning", "roundabout": "warning"}.get(kind, kind)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--dl", type=Path, default=DEFAULT_DL)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--level", default=DEFAULT_LEVEL)
    b.add_argument("--dl", type=Path, default=DEFAULT_DL)
    b.add_argument("--rules", type=Path, default=YAML_PATH)
    a = ap.parse_args(argv)
    rules = load_rules(getattr(a, "rules", YAML_PATH))
    try:
        if a.cmd == "fetch":
            for line in fetch(rules, a.dl):
                print(json.dumps(line))
            return 0
        m = build(rules, a.out, a.level, a.dl)
        print(f"wrote {len(m['faces'])} faces and the post under {a.out / FOLDER}")
        return 0
    except SignError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
