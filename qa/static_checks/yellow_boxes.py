"""Yellow box junctions (diagram 1043) against the OSM ways that map them (I-009, part of `--only lanemarks`).

MapNG's patch 0020 paints, for a UK level, every closed way tagged as a box (`road_marking=box_junction`, or `restriction` +
`crosshatch` with `reason=junction` or `colour=yellow`; `services/ukYellowBoxes.js` `isYellowBoxWay`, read here by
`box_specs_runner.mjs`) with DecalRoads named `uk_box_<b|h>_w<way id>_<n>`: `b` a border stretch (one per outline edge), `h` a
diagonal of the hatch. All use `uk_solid_yellow_cubewood`. Rules and why: docs/yellow_boxes.md.

A box is expected to be painted when all its corners are inside the map's road margin (0.015 of the map's width at each
edge), the outline does not cross itself and it is at least 4 m2. For each expected box the check measures, from the
DecalRoads and the OSM outline only (the plan's code is not reused):

  border      the outline is sampled every 0.25 m; each sample must lie within BORDER_TOL_M of a border stretch's centre line.
              The border's centre line is 0.1 m inside the outline (the paint's outer edge is the mapped outline); at a corner
              the inset vertex sits 0.1 / sin(half the angle) from the outline's, which MapNG holds to 0.3 m, and node
              coordinates are rounded to 1 mm, so BORDER_TOL_M is 0.35. A stretch of outline with no border within that is
              `yellow-box-border-short` (when more than 0.5 m is bare, the notch at an outer corner being 0.1 m).
              Every border node must lie within BORDER_TOL_M of the outline and not outside it by more than 5 cm:
              `yellow-box-border-off`.
  hatch       every diagonal ends within 5 cm of the border's centre line inside the outline (`yellow-box-hatch-outside`
              when a node is more than 0.15 m outside the outline: the clip failed); the diagonals lie in two directions
              90 +- 3 degrees apart (`yellow-box-hatch-angle`); their total length is within 10 % of
              2 x (area inside the border's centre line) / spacing, the spacing being 2.0 m for a shortest side under 9 m and
              2.5 m from 9 m (`yellow-box-hatch-spacing`); and every point of a 0.25 m grid inside the outline, more than
              0.2 m from it, is within spacing / 2 + 0.3 m of some paint (`yellow-box-hatch-gap`: the hatch does not cover the
              inside; spacing / 2 is the farthest point of two crossing families from both).
  material    every piece uses uk_solid_yellow_cubewood (`yellow-box-material`).
  missing     an expected box with no paint at all: `yellow-box-missing`.
  untagged    paint whose way is not an expected box (not mapped, or not paintable): `yellow-box-untagged`.

All findings are `high`. Zero boxes mapped and zero painted is a pass (the Slice has none).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box as shp_box
from shapely.ops import unary_union

from .geometry import finding
from .level import Level

NAME_RE = re.compile(r"^uk_box_(b|h)_w([0-9]+)_([0-9]+)$")
MATERIAL = "uk_solid_yellow_cubewood"
MAP_MARGIN = 0.015              # MapNG ROAD_EDGE_MARGIN, a fraction of the map's width
MIN_AREA_M2 = 4.0
INSET_M = 0.1                   # half the 200 mm border
BORDER_TOL_M = 0.35             # inset 0.1, a sharp corner held to 0.3 m, rounding
OUT_TOL_M = 0.05
BARE_M = 0.5
HATCH_OUT_M = 0.15
SAMPLE_M = 0.25
SPACING_NARROW_M, SPACING_WIDE_M, WIDE_FROM_M = 2.0, 2.5, 9.0
LENGTH_TOL = 0.10
ANGLE_TOL_DEG = 3.0
GAP_EXTRA_M = 0.3
RUNNER = Path(__file__).with_name("box_specs_runner.mjs")


def read_boxes(osm_path: Path, mapng_dir: Path | None) -> set | None:
    """The ids of the mapped boxes in the OSM file, by MapNG's reader; None when node or MapNG is missing."""
    node = shutil.which("node")
    mapng = next((Path(d) for d in (mapng_dir, Path(__file__).resolve().parents[2] / "third_party" / "mapng")
                  if d and (Path(d) / "services" / "ukYellowBoxes.js").exists()), None)
    if not node or not mapng:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "boxes.json"
        p = subprocess.run([node, str(RUNNER), str(mapng), str(osm_path), str(out)], capture_output=True, text=True, timeout=300)
        if p.returncode != 0 or not out.exists():
            raise RuntimeError(f"box_specs_runner failed (exit {p.returncode}): {(p.stderr or p.stdout).strip()[:300]}")
        return set(json.loads(out.read_text(encoding="utf-8"))["boxes"])


def placed_pieces(level: Level) -> dict:
    """{way id: {"b": [DecalRoad], "h": [DecalRoad]}} for the box paint of the level."""
    out: dict = {}
    for r in level.roads:
        m = NAME_RE.match(r.name)
        if m:
            out.setdefault(m.group(2), {"b": [], "h": []})[m.group(1)].append(r)
    return out


def _lines(decals) -> list:
    return [LineString(d.xy) for d in decals if len(d.xy) >= 2]


def _angle_deg(xy) -> float:
    return float(np.degrees(np.arctan2(xy[-1][1] - xy[0][1], xy[-1][0] - xy[0][0])) % 180.0)


def _short_side(poly: Polygon) -> float:
    rect = poly.minimum_rotated_rectangle
    pts = list(rect.exterior.coords)
    sides = sorted(float(np.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])) for i in range(2))
    return sides[0]


def _samples(poly: Polygon, step: float) -> list:
    """Points along the outline every `step` metres."""
    ring = poly.exterior
    n = max(8, int(np.ceil(ring.length / step)))
    return [ring.interpolate(i * ring.length / n) for i in range(n)]


def check_yellow_boxes(level: Level, boxes: set | None) -> tuple[list[dict], dict]:
    """The box paint of the level against the mapped boxes. `boxes` is `read_boxes`' result."""
    info = {"mapped": 0, "expected": 0, "painted": 0, "boxes": []}
    if boxes is None:
        return ([finding("check-not-run", where="yellow boxes", severity="medium",
                         detail="node or third_party/mapng (services/ukYellowBoxes.js) not found: yellow boxes not checked")], info)
    out: list[dict] = []
    half = level.size_m / 2 - MAP_MARGIN * level.size_m
    inside = shp_box(-half, -half, half, half)
    placed = placed_pieces(level)
    expected: set = set()

    for f in level.osm:
        if f.type != "road_marking" or f.id not in boxes:
            continue
        info["mapped"] += 1
        xy = np.asarray(f.xy, dtype=float)
        if len(xy) >= 2 and np.allclose(xy[0], xy[-1]):
            xy = xy[:-1]
        if len(xy) < 3:
            continue
        poly = Polygon(xy)
        if not poly.is_valid or poly.area < MIN_AREA_M2 or not all(inside.contains(Point(float(x), float(y))) for x, y in xy):
            continue                                  # the export does not paint it (outside the margin, tiny, crossing itself)
        expected.add(f.id)
        info["expected"] += 1
        c = poly.representative_point()
        where = f"box way {f.id}"
        pieces = placed.get(f.id, {"b": [], "h": []})
        border, hatch = pieces["b"], pieces["h"]
        rec = {"id": f.id, "outline_m": round(poly.exterior.length, 2), "area_m2": round(poly.area, 1),
               "border_pieces": len(border), "diagonals": len(hatch)}
        info["boxes"].append(rec)
        if not border and not hatch:
            out.append(finding("yellow-box-missing", c.x, c.y, where, "high", poly.area, "m2",
                               f"mapped box of {poly.area:.1f} m2 ({poly.exterior.length:.1f} m round) has no paint"))
            continue
        info["painted"] += 1

        # material
        for d in border + hatch:
            if d.material != MATERIAL:
                out.append(finding("yellow-box-material", d.xy[0][0], d.xy[0][1], d.name, "high",
                                   detail=f"{d.material}, not {MATERIAL}"))
                break

        # border
        blines = _lines(border)
        bunion = unary_union(blines) if blines else None
        rec["border_painted_m"] = round(sum(ln.length for ln in blines), 2)
        bare = 0.0
        if bunion is None:
            bare = poly.exterior.length
        else:
            ring = poly.exterior
            n = max(8, int(np.ceil(ring.length / SAMPLE_M)))
            step = ring.length / n
            bare = sum(step for i in range(n) if bunion.distance(ring.interpolate(i * step)) > BORDER_TOL_M)
        rec["border_bare_m"] = round(bare, 2)
        if bare > BARE_M:
            out.append(finding("yellow-box-border-short", c.x, c.y, where, "high", bare, "metres of outline with no border",
                               f"outline {poly.exterior.length:.1f} m, border drawn {rec['border_painted_m']:.1f} m, "
                               f"{bare:.1f} m of the outline has no border within {BORDER_TOL_M} m"))
        worst = 0.0
        for d in border:
            for x, y in d.xy:
                p = Point(float(x), float(y))
                dist = poly.exterior.distance(p)
                worst = max(worst, dist)
                if dist > BORDER_TOL_M or (not poly.contains(p) and dist > OUT_TOL_M):
                    out.append(finding("yellow-box-border-off", x, y, d.name, "high", dist, "metres from the outline",
                                       f"a border node lies {dist:.2f} m from the mapped outline "
                                       f"({'outside' if not poly.contains(p) else 'inside'}; allowed {BORDER_TOL_M} m, out {OUT_TOL_M} m)"))
                    break
        rec["border_max_offset_m"] = round(worst, 3)

        # hatch
        inner = poly.buffer(-INSET_M, join_style=2, mitre_limit=5.0)
        spacing = SPACING_NARROW_M if _short_side(poly) < WIDE_FROM_M else SPACING_WIDE_M
        dlines = _lines(hatch)
        dlen = sum(ln.length for ln in dlines)
        rec.update({"spacing_m": spacing, "diagonal_m": round(dlen, 1)})
        want = 2 * inner.area / spacing if not inner.is_empty else 0.0
        rec["diagonal_expected_m"] = round(want, 1)
        if not dlines:
            out.append(finding("yellow-box-hatch-gap", c.x, c.y, where, "high", poly.area, "m2",
                               "the box has a border and no diagonals"))
        else:
            if want > 0 and abs(dlen - want) > LENGTH_TOL * want:
                out.append(finding("yellow-box-hatch-spacing", c.x, c.y, where, "high", dlen - want, "metres of diagonal",
                                   f"{len(dlines)} diagonals paint {dlen:.1f} m; {want:.1f} m expected for {spacing} m spacing "
                                   f"(2 x {inner.area:.1f} m2 / {spacing})"))
            angles = [_angle_deg(d.xy) for d in hatch if len(d.xy) >= 2]
            ref = angles[0]
            bad = [a for a in angles if min(abs((a - ref) % 180), abs((ref - a) % 180)) > ANGLE_TOL_DEG
                   and abs(((a - ref) % 180) - 90) > ANGLE_TOL_DEG]
            if bad:
                out.append(finding("yellow-box-hatch-angle", c.x, c.y, where, "high", len(bad), "diagonals",
                                   f"{len(bad)} of {len(angles)} diagonals are not at 90 degrees to the others"))
            over = 0.0
            for d in hatch:
                for x, y in d.xy:
                    p = Point(float(x), float(y))
                    if not poly.contains(p):
                        over = max(over, poly.exterior.distance(p))
            rec["diagonal_max_overshoot_m"] = round(over, 3)
            if over > HATCH_OUT_M:
                out.append(finding("yellow-box-hatch-outside", c.x, c.y, where, "high", over, "metres outside the outline",
                                   f"a diagonal reaches {over:.2f} m outside the outline (it is not clipped)"))
            # does the hatch cover the inside: every point of a grid, clear of the border, near some paint
            paint = unary_union(dlines + blines)
            core = poly.buffer(-2 * INSET_M)
            far = 0.0
            miss = 0
            if not core.is_empty:
                minx, miny, maxx, maxy = core.bounds
                for gx in np.arange(minx, maxx + SAMPLE_M, SAMPLE_M):
                    for gy in np.arange(miny, maxy + SAMPLE_M, SAMPLE_M):
                        p = Point(float(gx), float(gy))
                        if not core.contains(p):
                            continue
                        dist = paint.distance(p)
                        far = max(far, dist)
                        miss += dist > spacing / 2 + GAP_EXTRA_M
            rec["hatch_max_distance_m"] = round(far, 2)
            if miss:
                out.append(finding("yellow-box-hatch-gap", c.x, c.y, where, "high", miss * SAMPLE_M * SAMPLE_M, "m2 not covered",
                                   f"{miss} grid points inside the box are more than {spacing / 2 + GAP_EXTRA_M:.2f} m from any paint "
                                   f"(farthest {far:.2f} m)"))

    for wid, pieces in sorted(placed.items()):
        if wid not in expected:
            d = (pieces["b"] + pieces["h"])[0]
            n = len(pieces["b"]) + len(pieces["h"])
            out.append(finding("yellow-box-untagged", d.xy[0][0], d.xy[0][1], f"way {wid}", "high", n, "decals",
                               f"{n} decal(s) paint a yellow box for way {wid}, which is not a mapped box inside the map"))
    return out, info
