"""Sign facing and side check (T-409): every UK sign the level places faces the traffic it serves and stands on its nearside.

A placed sign is the TSStatic `sign_<kind>_<n>` whose shape is one of ours (`.../art/uk_signs_cubewood/uk_sign_*_cubewood.dae`; the
`sign_post_<n>` beside it is not a sign). Its face looks along local -Y, which the object's `rotationMatrix` (rows are the local axes in
world space, as MapNG writes it: `[c, s, 0, -s, c, 0, 0, 0, 1]`) turns into the world direction `n = -(row 1)`. Traffic that can read it
travels along `-n`.

For each sign, in the OSM road network of the level (the ways a vehicle can use):

  1. the road it serves is the nearest way within `sign_road_m` whose line, where it passes the sign, runs within `sign_angle_deg` of the
     travel axis (either way along it). None found: `sign-no-road`. A `no_entry` serves the nearest one-way way whose permitted direction
     runs against the sign's travel (it stands where that way meets the road its wrong-way traffic comes from), if there is one.
  2. facing: that angle (the face normal against the travel direction of the way where it passes the sign) is the facing error;
     the tolerance is 30 degrees: a sign is turned to its road's direction at its own spot, but the road bends within the metres between
     the sign and the nearest point of its line, the OSM line is not the drawn road, and `settleSigns` may have moved the sign sideways
     off the lanes (it keeps the yaw). The largest and mean error are in the info. `sign-wrong-facing` is a sign with no readable rotation.
  3. side: the sign stands to the left of the travel direction (the nearside of left-hand traffic), else `sign-wrong-side`.
  4. one-way ways: the sign's travel must be the way's permitted direction, except `no_entry` (it faces the drivers who would enter
     the wrong way: they travel against it); else `sign-wrong-direction`.

Also the shape itself: the front of a plate (the triangles of material MESH_MATERIAL_0 .. n) must have normals -Y and be wound to
agree, else `sign-shape-orientation`. Counts per kind (placed, ok, failed) are returned in the info dict.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from .geometry import dedupe_points, finding
from .level import DRIVABLE_HIGHWAYS, Level

SHAPE_RE = re.compile(r"^/levels/[^/]+/art/uk_signs_cubewood/(uk_sign_(?!post)[A-Za-z0-9_]+_cubewood\.dae)$")
NAME_RE = re.compile(r"^sign_(?!post_)([A-Za-z0-9_]+?)_\d+$")
LEFT_HAND = True


def _oneway(tags: dict) -> int:
    v = str(tags.get("oneway", "")).strip().lower()
    if v in ("-1", "reverse"):
        return -1
    if v in ("yes", "1", "true"):
        return 1
    if tags.get("junction") == "roundabout" or tags.get("highway") in ("motorway", "motorway_link"):
        return 1
    return 0


def face_normal(obj: dict) -> np.ndarray | None:
    """World direction the sign's face looks along (local -Y), or None without a rotation matrix."""
    m = obj.get("rotationMatrix")
    if not m or len(m) != 9:
        return None
    n = -np.array([m[3], m[4], m[5]], dtype=float)[:2]
    ln = float(np.hypot(*n))
    return n / ln if ln > 1e-9 else None


def placed_signs(level: Level) -> list[dict]:
    """[{name, kind, shape, x, y, normal}] for every plate of our UK signs."""
    out = []
    for o in level.objects:
        if o.get("class") != "TSStatic":
            continue
        m = SHAPE_RE.match(str(o.get("shapeName", "")))
        k = NAME_RE.match(str(o.get("name", "")))
        if not m or not k:
            continue
        pos = o.get("position") or [0, 0, 0]
        out.append({"name": o["name"], "kind": k.group(1), "shape": m.group(1), "x": float(pos[0]), "y": float(pos[1]),
                    "normal": face_normal(o)})
    return out


def _shape_front_problems(text: str) -> list[str]:
    """Problems with the front of a plate shape: normals not -Y, or triangles wound the other way."""
    ns = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
    root = ET.fromstring(text)
    geo = root.find(".//c:geometry/c:mesh", ns)
    if geo is None:
        return ["no mesh"]

    def floats(src_id: str) -> np.ndarray:
        el = geo.find(f"c:source[@id='{src_id}']/c:float_array", ns)
        return np.array(el.text.split(), dtype=float)

    pos = floats("Mesh1-position").reshape(-1, 3)
    nrm = floats("Mesh1-normal").reshape(-1, 3)
    problems = []
    fronts = [t for t in geo.findall("c:triangles", ns) if t.get("material", "").startswith("MESH_MATERIAL_") and not t.get("material", "").endswith("METAL")]
    if not fronts:
        return ["no front triangles"]
    for t in fronts:
        idx = np.array(t.find("c:p", ns).text.split(), dtype=int).reshape(-1, 3)
        bad_n = sum(1 for i in idx.ravel() if not np.allclose(nrm[i], (0, -1, 0), atol=1e-6))
        if bad_n:
            problems.append(f"{bad_n} front vertices with a normal other than -Y")
        flipped = 0
        for a, b, c in idx:
            geom_n = np.cross(pos[b] - pos[a], pos[c] - pos[a])
            if geom_n[1] >= 0:
                flipped += 1
        if flipped:
            problems.append(f"{flipped} front triangles wound toward +Y")
    return problems


def check_sign_facing(level: Level, c: dict) -> tuple[list[dict], dict]:
    angle_tol = float(c.get("sign_angle_deg", 30.0))
    reach = float(c.get("sign_road_m", 15.0))
    signs = placed_signs(level)
    ways, lines, tree = road_network(level)
    findings: list[dict] = []
    per_kind: dict[str, Counter] = {}
    angles: list[float] = []

    def fail(kind: str, s: dict, detail: str, value=None, where="", metric="metres"):
        findings.append(finding(kind, s["x"], s["y"], where or s["name"], "high", value, metric if value is not None else "", detail))
        per_kind[s["kind"]]["failed"] += 1

    for s in signs:
        per_kind.setdefault(s["kind"], Counter())["placed"] += 1
        if s["normal"] is None:
            fail("sign-wrong-facing", s, "the sign has no rotation matrix to read a facing from")
            continue
        cands = serving_candidates(s, ways, lines, tree, reach, angle_tol)
        best = cands[0] if cands else None
        if s["kind"] == "no_entry":
            # a No Entry sign stands where a one-way road meets the road its wrong-way traffic comes from: it serves the
            # nearest one-way way within reach whose permitted direction runs against the sign's travel
            for b in cands:
                ow = _oneway(ways[b["i"]].tags)
                if ow and float(np.dot(b["t"], _way_direction(lines[b["i"]], ways[b["i"]], b["c"]) * ow)) < 0:
                    best = b
                    break
        if best is None:
            fail("sign-no-road", s, f"no vehicle road within {reach:g} m runs within {angle_tol:g} degrees of the sign's travel axis",
                 where=f"{s['name']} ({s['kind']})")
            continue
        way = ways[best["i"]]
        angles.append(best["ang"])
        ok = True
        # side: left of the travel direction for traffic that keeps left
        off = np.array([s["x"] - best["c"].x, s["y"] - best["c"].y])
        side = float(best["t"][0] * off[1] - best["t"][1] * off[0])   # > 0: to the left of the travel direction
        if (side > 0) != LEFT_HAND:
            fail("sign-wrong-side", s, f"stands {abs(side):.1f} m to the {'right' if LEFT_HAND else 'left'} of the traffic it serves "
                 f"(OSM way {way.id}, {way.tags.get('highway')})", abs(side), f"{s['name']} ({s['kind']})")
            ok = False
        # one-way ways
        ow = _oneway(way.tags)
        if ow:
            along = _way_direction(lines[best["i"]], way, best["c"])
            same = float(np.dot(best["t"], along * ow)) > 0
            if same == (s["kind"] == "no_entry"):
                fail("sign-wrong-direction", s, f"{s['kind']} sign on one-way OSM way {way.id}: its traffic travels "
                     f"{'with' if same else 'against'} the permitted direction", where=f"{s['name']} ({s['kind']})")
                ok = False
        if ok:
            per_kind[s["kind"]]["ok"] += 1

    shape_info = {}
    for shape in sorted({s["shape"] for s in signs}):
        path = f"{level.base}art/uk_signs_cubewood/{shape}"
        try:
            problems = _shape_front_problems(level.zf.read(path).decode("utf-8"))
        except KeyError:
            problems = ["shape file missing from the level"]
        shape_info[shape] = problems
        for pr in problems:
            findings.append(finding("sign-shape-orientation", where=shape, severity="high", detail=pr))
    info = {
        "signs": len(signs),
        "by_kind": {k: {"placed": v["placed"], "ok": v["ok"], "failed": v["failed"]} for k, v in sorted(per_kind.items())},
        "max_angle_deg": round(max(angles), 2) if angles else None,
        "mean_angle_deg": round(sum(angles) / len(angles), 2) if angles else None,
        "tolerance_deg": angle_tol,
        "shapes_checked": len(shape_info),
        "shapes_with_problems": sum(1 for v in shape_info.values() if v),
    }
    return findings, info


def serving_candidates(s: dict, ways: list, lines: list, tree, reach: float, angle_tol: float) -> list[dict]:
    """The ways within `reach` of the sign whose line, where it passes the sign, runs within `angle_tol` degrees of the sign's travel axis,
    nearest first: [{d, i, t, ang, c}] with the way's index, its unit direction along the traffic the sign faces, the angle in
    degrees and the point of the line nearest the sign."""
    travel = -s["normal"]                      # the direction of the traffic that reads the sign
    p = Point(s["x"], s["y"])
    cands = []
    for i in (tree.query(p.buffer(reach)) if tree else []):
        ln = lines[i]
        d = ln.distance(p)
        if d > reach:
            continue
        at = ln.project(p)
        a, b = ln.interpolate(max(0.0, at - 1.0)), ln.interpolate(min(ln.length, at + 1.0))
        t = np.array([b.x - a.x, b.y - a.y])
        tn = float(np.hypot(*t))
        if tn < 1e-9:
            continue
        t /= tn
        dot = float(np.dot(travel, t))
        ang = math.degrees(math.acos(max(-1.0, min(1.0, abs(dot)))))
        if ang <= angle_tol:
            cands.append({"d": d, "i": i, "t": t if dot >= 0 else -t, "ang": ang, "c": ln.interpolate(at)})
    cands.sort(key=lambda b: b["d"])
    return cands


def road_network(level: Level) -> tuple[list, list, object]:
    """(ways, their lines, STRtree) of the roads a vehicle can use."""
    ways = [f for f in level.osm if f.type == "road" and f.tags.get("highway") in DRIVABLE_HIGHWAYS and len(f.xy) >= 2]
    lines = [LineString(dedupe_points(f.xy)) for f in ways]
    return ways, lines, (STRtree(lines) if lines else None)


def _way_direction(line: LineString, way, pt) -> np.ndarray:
    """Unit direction of the way's node order at `pt` (a point on its line)."""
    at = line.project(pt)
    a, b = line.interpolate(max(0.0, at - 1.0)), line.interpolate(min(line.length, at + 1.0))
    v = np.array([b.x - a.x, b.y - a.y])
    n = float(np.hypot(*v))
    return v / n if n else v
