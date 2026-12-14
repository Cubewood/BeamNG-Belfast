"""Bus lane, cycle lane and kerbside yellow lines against the OSM tags that ask for them (T-410, `--only lanemarks`).

MapNG's patch 0019 draws, for a UK level, a DecalRoad per tagged way, side and kind, named
`uk_<bus|cym|cya|ys|yd>_<l|r>_w<feature id>_<n>` (`l` the way's left, `r` its right; `n` counts the line's pieces over the whole
level, so a line spread over several road folders stays unique; a piece cut at a crossing road adds `_<k>`; the name is short because the export cuts names at 48 letters). What the tags ask for is read by MapNG's own reader (`lane_specs_runner.mjs`, `services/ukLaneMarkings.js`).

For each tagged feature, kind and side:

  tagged length   the OSM line's length inside the map, less MapNG's road margin (0.015 of the map's width at each edge).
  placed length   how far along the OSM line the decals run: every decal node is projected onto the line and the
                  distances between consecutive nodes are added. This is the stretch the paint covers, so an offset curve's
                  own length on a bend does not count (the offset line's length differs from the centre line's by up to
                  the offset over the radius).
  tolerance       the line may be shorter than the tag by what the export trims, no more. Where another drivable way W
                  meets the line (a shared OSM vertex), the paint cut removes W's carriageway, 2 m beyond each side of it, and
                  the kerb return of the mouth: a bus lane line runs about 3 m off the way's centre, where the mouth has flared
                  by its corner radius (6 m on residential streets), so the cut reaches about 3 m further each side than W's
                  edge plus margin. The junction trim removes 4 m at a way end:
                  - at a way end: max(4 m, half W's width + 2 m + 3 m);
                  - at a vertex inside the way: W's width + 2 x (2 m + 3 m);
                  - W's width is its `width` tag (DfI width; MapNG's road widths step sets it) or, untagged, 14 m (4 m for a footway, path,
                    cycleway, pedestrian way or bridleway: they cut a line where they cross it too);
                  - 1 m (SLOP_M) for node spacing and rounding, also as the allowed excess (a line never runs past the tag).
                  A way end that is a dead end or the map's edge gets no allowance. Measured on the city_south export
                  (H:/BelfastData/mapng/t410/city): the cuts at 6 to 6.6 m side roads are 14.8 to 15.3 m long, the model gives
                  16.0 to 16.6 m.
                  A tag needs a line only where the export can leave one: when the tagged length less the allowance and the
                  1 m is under 3 m (cutNodes' shortest piece), the line may be trimmed away entirely and its absence is not a
                  finding (`fully_trimmable` in the info; a 8 m way between two junctions is one).

Findings (all `high`; this is the Done-when of T-410 "static checks match the tagged lengths"):
  lane-line-missing      a tagged side with no decal at all
  lane-line-short        placed shorter than tagged by more than the tolerance
  lane-line-long         placed longer than tagged by more than 1 m
  lane-line-gap          a stretch inside the map with no line that is not within reach of a junction (the length tolerance
                         is a total; this is each gap on its own: one that no junction explains is a line missing there)
  lane-line-untagged     a decal with no tag asking for it
  lane-line-wrong-side   the decal lies on the other side of the way (median signed offset against the tag)
  lane-line-material     a decal that does not use its kind's material
  duplicate-object-name  two scene objects with one name (BeamNG finds objects by name); every object in the level is counted, so
                         this runs whatever the tags say

Info: per feature, kind and side: tagged and placed metres, the tolerance, and the shortfall. Zero tagged, zero placed is a
pass (the Slice has no such tags).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, box

from .geometry import finding
from .level import DRIVABLE_HIGHWAYS, Level

NAME_RE = re.compile(r"^uk_(bus|cym|cya|ys|yd)_([lr])_w([0-9]+(?:_seg_[0-9]+)?)_[0-9]+(?:_[0-9]+)?$")
KIND_OF = {"bus": "bus", "cym": "cycle_mandatory", "cya": "cycle_advisory", "ys": "yellow_single", "yd": "yellow_double"}
MATERIALS = {
    "bus": {"uk_solid_white_cubewood"},
    "cycle_mandatory": {"uk_solid_white_cubewood"},
    "cycle_advisory": {"uk_warning_1004_cubewood", "uk_warning_1004_1_cubewood"},
    "yellow_single": {"uk_solid_yellow_cubewood"},
    "yellow_double": {"uk_double_yellow_1018_1_cubewood"},
}
MAP_MARGIN = 0.015          # MapNG ROAD_EDGE_MARGIN, a fraction of the map's width
UNTAGGED_WIDTH_M = 14.0
PATH_HIGHWAYS = {"footway", "path", "cycleway", "pedestrian", "bridleway"}   # also cut a line where they cross it
UNTAGGED_PATH_WIDTH_M = 4.0
CUT_MARGIN_M = 2.0       # the paint cut's margin beyond a crossing carriageway (PAINT_CUT_MARGIN_M.line)
FLARE_M = 3.0            # the mouth's kerb return, reached by a line 3 m off the centre (measured: see the docstring)
MIN_PIECE_M = 3.0        # roadMarkingCuts.cutNodes' shortest piece
TRIM_M = 4.0             # JUNCTION_MARKING_TRIM_M
SLOP_M = 1.0
SIDE_MIN_OFFSET_M = 0.3
RUNNER = Path(__file__).with_name("lane_specs_runner.mjs")


def _key(ll) -> tuple:
    return (round(ll[0], 7), round(ll[1], 7))


def _coverage(line: LineString, xy: np.ndarray) -> float:
    """Metres of `line` the node chain xy runs along (projection of each node, steps added, jumps skipped)."""
    s = np.array([line.project(Point(float(x), float(y))) for x, y in xy])
    total = 0.0
    for i in range(1, len(xy)):
        step = abs(s[i] - s[i - 1])
        d = float(np.hypot(*(xy[i] - xy[i - 1])))
        if step <= 3.0 * d + 5.0:
            total += step
    return total


def _span(line: LineString, xy: np.ndarray):
    """The stretch (s0, s1) of `line` one decal covers, from its first to its last projected node."""
    s = [line.project(Point(float(x), float(y))) for x, y in xy]
    return min(s), max(s)


def _gaps(ranges: list, covered: list) -> list:
    """Uncovered stretches [(a, b)] of the ranges, given the covered intervals."""
    out = []
    iv = sorted(covered)
    for a, b in ranges:
        pos = a
        for c0, c1 in iv:
            if c1 <= pos:
                continue
            if c0 >= b:
                break
            if c0 > pos:
                out.append((pos, min(c0, b)))
            pos = max(pos, c1)
        if pos < b:
            out.append((pos, b))
    return out


def _side_offset(line: LineString, xy: np.ndarray) -> float:
    """Median signed offset of the nodes from the line: positive on its left (travelling along its node order)."""
    out = []
    for x, y in xy:
        p = Point(float(x), float(y))
        s = line.project(p)
        a = line.interpolate(max(0.0, s - 0.5))
        b = line.interpolate(min(line.length, s + 0.5))
        tx, ty = b.x - a.x, b.y - a.y
        n = float(np.hypot(tx, ty))
        if n < 1e-9:
            continue
        q = line.interpolate(s)
        out.append((tx * (y - q.y) - ty * (x - q.x)) / n)
    return float(np.median(out)) if out else 0.0


def read_specs(osm_path: Path, mapng_dir: Path | None) -> dict | None:
    """MapNG's reading of the tags: {feature id: [{kind, side, timed?}]}, or None when node or MapNG is missing."""
    node = shutil.which("node")
    mapng = next((Path(d) for d in (mapng_dir, Path(__file__).resolve().parents[2] / "third_party" / "mapng")
                  if d and (Path(d) / "services" / "ukLaneMarkings.js").exists()), None)
    if not node or not mapng:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "specs.json"
        p = subprocess.run([node, str(RUNNER), str(mapng), str(osm_path), str(out)], capture_output=True, text=True, timeout=300)
        if p.returncode != 0 or not out.exists():
            raise RuntimeError(f"lane_specs_runner failed (exit {p.returncode}): {(p.stderr or p.stdout).strip()[:300]}")
        return json.loads(out.read_text(encoding="utf-8"))


def placed_groups(level: Level) -> dict:
    """{(feature id, kind, side): [DecalRoad]} for the lane-line decals of the level."""
    groups: dict = {}
    for r in level.roads:
        m = NAME_RE.search(r.name)
        if m:
            groups.setdefault((m.group(3), KIND_OF[m.group(1)], "left" if m.group(2) == "l" else "right"), []).append(r)
    return groups


def check_duplicate_names(level: Level) -> list[dict]:
    """`duplicate-object-name` (high) for every name used by more than one DecalRoad or scene object of the level."""
    names: dict = {}
    for n, xy in [(r.name, r.xy[0]) for r in level.roads] + [(o.get("name"), (o.get("position") or [0, 0])[:2]) for o in level.objects]:
        if n:
            names.setdefault(n, []).append(xy)
    return [finding("duplicate-object-name", xy[0][0], xy[0][1], n, "high", len(xy), "objects",
                    f"{len(xy)} objects are named {n}") for n, xy in sorted(names.items()) if len(xy) > 1]


def check_lane_lines(level: Level, c: dict, specs: dict | None) -> tuple[list[dict], dict]:
    """Per tagged feature, kind and side: tagged against placed length. `specs` is `read_specs`' result."""
    info = {"tagged_sides": 0, "placed_sides": 0, "tagged_m": 0.0, "placed_m": 0.0, "by_kind": {}, "ways": []}
    if specs is None:
        return ([finding("check-not-run", where="lanemarks", severity="medium",
                         detail="node or third_party/mapng (services/ukLaneMarkings.js) not found: lane lines not checked")], info)
    out: list[dict] = []
    half = level.size_m / 2 - MAP_MARGIN * level.size_m
    inside = box(-half, -half, half, half)
    drivable = [f for f in level.osm if f.type == "road" and f.tags.get("highway") in DRIVABLE_HIGHWAYS | PATH_HIGHWAYS and len(f.xy) >= 2]
    shared: dict = {}                  # vertex -> {way id: its width}
    for f in drivable:
        try:
            width = float(str(f.tags.get("width", "")).split()[0])
        except (ValueError, IndexError):
            width = UNTAGGED_PATH_WIDTH_M if f.tags.get("highway") in PATH_HIGHWAYS else UNTAGGED_WIDTH_M
        for v in {_key(p) for p in f.lonlat}:
            shared.setdefault(v, {})[f.id.split("_seg")[0]] = width
    by_id = {f.id: f for f in level.osm if f.type == "road" and len(f.xy) >= 2}
    placed = placed_groups(level)
    seen = set()

    for fid, wanted in specs.items():
        f = by_id.get(fid)
        if f is None:
            continue
        line = LineString(f.xy)
        base = fid.split("_seg")[0]
        clipped = line.intersection(inside)
        tagged = clipped.length
        ends = [(0, f.lonlat[0], f.xy[0]), (1, f.lonlat[-1], f.xy[-1])]
        allow = 0.0

        reach: list = []               # (s, reach in metres each side) of every junction on the way

        def meeting(ll, xy):
            """Widths of the other drivable ways at this vertex, when it is inside the map."""
            if not inside.contains(Point(float(xy[0]), float(xy[1]))):
                return []
            return [w for k, w in shared.get(_key(ll), {}).items() if k != base]

        for _, ll, xy in ends:
            w = meeting(ll, xy)
            if w:
                allow += max(TRIM_M, max(w) / 2 + CUT_MARGIN_M + FLARE_M)
                reach.append((line.project(Point(float(xy[0]), float(xy[1]))), max(TRIM_M, max(w) / 2 + CUT_MARGIN_M + FLARE_M)))
        for ll, xy in zip(f.lonlat[1:-1], f.xy[1:-1]):
            w = meeting(ll, xy)
            if w:
                allow += sum(w) + 2 * (CUT_MARGIN_M + FLARE_M)
                reach.append((line.project(Point(float(xy[0]), float(xy[1]))), sum(w) / 2 + CUT_MARGIN_M + FLARE_M))
        pieces = list(clipped.geoms) if hasattr(clipped, "geoms") else ([clipped] if clipped.length else [])
        ranges = []
        for g in pieces:
            c = list(g.coords)
            a, b = line.project(Point(*c[0])), line.project(Point(*c[-1]))
            ranges.append((min(a, b), max(a, b)))
        for spec in wanted:
            kind, side = spec["kind"], spec["side"]
            key = (fid, kind, side)
            seen.add(key)
            decals = placed.get(key, [])
            if tagged < 3.0:
                continue                      # a stub inside the map margin: nothing to draw
            mid = line.interpolate(0.5, normalized=True)
            where = f"way {fid} {side} {kind}"
            info["tagged_sides"] += 1
            info["tagged_m"] += tagged
            k = info["by_kind"].setdefault(kind, {"tagged": 0, "placed": 0, "tagged_m": 0.0, "placed_m": 0.0})
            k["tagged"] += 1
            k["tagged_m"] += tagged
            if not decals and tagged - allow - SLOP_M < MIN_PIECE_M:
                info["trimmed_away"] = info.get("trimmed_away", 0) + 1
                info["ways"].append({"id": fid, "kind": kind, "side": side, "tagged_m": round(tagged, 1), "placed_m": 0.0,
                                     "allow_m": round(allow, 1), "fully_trimmable": True})
                continue
            if not decals:
                out.append(finding("lane-line-missing", mid.x, mid.y, where, "high", tagged, "metres tagged",
                                   f"{kind} on the {side} of the way is tagged for {tagged:.1f} m and nothing is drawn"))
                info["ways"].append({"id": fid, "kind": kind, "side": side, "tagged_m": round(tagged, 1), "placed_m": 0.0,
                                     "allow_m": round(allow, 1)})
                continue
            length = sum(_coverage(line, d.xy) for d in decals)
            info["placed_sides"] += 1
            info["placed_m"] += length
            k["placed"] += 1
            k["placed_m"] += length
            info["ways"].append({"id": fid, "kind": kind, "side": side, "tagged_m": round(tagged, 1),
                                 "placed_m": round(length, 1), "allow_m": round(allow, 1), "pieces": len(decals)})
            if length < tagged - allow - SLOP_M:
                out.append(finding("lane-line-short", mid.x, mid.y, where, "high", tagged - length, "metres short",
                                   f"{kind} {side}: tagged {tagged:.1f} m, drawn {length:.1f} m; the export may trim {allow:.1f} m "
                                   f"(+{SLOP_M:g} m)"))
            if length > tagged + SLOP_M:
                out.append(finding("lane-line-long", mid.x, mid.y, where, "high", length - tagged, "metres over",
                                   f"{kind} {side}: tagged {tagged:.1f} m, drawn {length:.1f} m"))
            spans = [_span(line, d.xy) for d in decals]
            for g0, g1 in _gaps(ranges, spans):
                if g1 - g0 <= SLOP_M:
                    continue
                unexplained = _gaps([(g0, g1)], [(s - rr - SLOP_M, s + rr + SLOP_M) for s, rr in reach])
                for u0, u1 in unexplained:
                    if u1 - u0 > SLOP_M:
                        p = line.interpolate((u0 + u1) / 2)
                        out.append(finding("lane-line-gap", p.x, p.y, where, "high", u1 - u0, "metres",
                                           f"{kind} {side}: no line from {u0:.0f} to {u1:.0f} m along the way, {u1 - u0:.1f} m, "
                                           f"and no junction within reach explains it"))
            offs = [_side_offset(line, d.xy) for d in decals]
            off = float(np.median(offs))
            if (side == "left") != (off > 0) or abs(off) < SIDE_MIN_OFFSET_M:
                out.append(finding("lane-line-wrong-side", mid.x, mid.y, where, "high", off, "metres (left positive)",
                                   f"{kind} is tagged on the {side} but its median offset from the way is {off:.2f} m"))
            for d in decals:
                if d.material not in MATERIALS[kind]:
                    out.append(finding("lane-line-material", d.xy[0][0], d.xy[0][1], d.name, "high",
                                       detail=f"{kind} uses {d.material}, not one of {sorted(MATERIALS[kind])}"))
                    break

    for key, decals in sorted(placed.items()):
        if key not in seen:
            fid, kind, side = key
            d = decals[0]
            out.append(finding("lane-line-untagged", d.xy[0][0], d.xy[0][1], f"way {fid} {side} {kind}", "high", len(decals),
                               "decals", f"{len(decals)} decal(s) draw a {kind} line on the {side} of way {fid}, whose tags do not ask for it"))
    info["tagged_m"] = round(info["tagged_m"], 1)
    info["placed_m"] = round(info["placed_m"], 1)
    for k in info["by_kind"].values():
        k["tagged_m"] = round(k["tagged_m"], 1)
        k["placed_m"] = round(k["placed_m"], 1)
    return out, info
