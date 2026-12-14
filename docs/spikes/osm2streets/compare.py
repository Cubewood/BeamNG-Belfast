"""T-405: MapNG's drawn junctions (a level zip) against osm2streets on the same pinned OSM, five junctions.

Usage (from the repository root):
    uv run --no-project --python 3.12 --with numpy --with shapely --with pillow --with scipy python -I \
        docs/spikes/osm2streets/compare.py <level.zip> <slice_highways.osm> <o2s_driver.exe> <out_dir> [junctions.json]

For each junction: runs the osm2streets driver on a square clip, rasterises both sides at 4 px/m and writes
`<name>_before.png`, `<name>_after.png`, `<name>_pair.png` and one `results.json`. No game, no network.
World coordinates are MapNG's (metres from the map centre, x east, y north), via its own linear projection.
"""
import json, re, struct, subprocess, sys, xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import ndimage
import shapely
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon, box, shape

REPO = Path(__file__).resolve().parents[3]      # docs/spikes/osm2streets/compare.py -> repository root
sys.path.insert(0, str(REPO))
from qa.static_checks.level import load_level          # noqa: E402
from qa.static_checks.kerbs import level_kerb_faces    # noqa: E402
from qa.static_checks.geometry import dedupe_points    # noqa: E402

ZIP, OSM, DRIVER, OUT = (Path(a) for a in sys.argv[1:5])
OUT.mkdir(parents=True, exist_ok=True)
JUNCTIONS = json.loads(Path(sys.argv[5]).read_text()) if len(sys.argv) > 5 else {
    "j1_hospital_milltown": {"c": [38, 261], "r": 110, "label": "Hospital Road / Milltown Road (signals, slip roads)"},
    "j2_milltown_belvoir": {"c": [-98, 386], "r": 80, "label": "Milltown Road / Belvoir Road (signals)"},
    "j3_hospital_newtownbreda": {"c": [175, 282], "r": 90, "label": "Hospital Road / Newtownbreda Road / Purdysburn Road (fork)"},
    "j4_c302_roundabout": {"c": [457, 876], "r": 80, "label": "C302 roundabout, Newtownbreda Road"},
    "j5_old_milltown_belvoir_dr": {"c": [-783, 595], "r": 80, "label": "Old Milltown Road / Belvoir Drive (signals)"},
}
DFI = Path(r"H:/BelfastData/dfi/widths_slice.json")
S = 4.0                    # px per metre
ZONE_M = 45.0              # junction zone radius for node and intersection counts
CARRIAGEWAY = {"Driving", "Parking", "Shoulder", "Biking", "Bus", "SharedLeftTurn", "Construction"}
WALK = {"Sidewalk", "Footway", "SharedUse"}
VEHICLE_HW = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary",
              "secondary_link", "tertiary", "tertiary_link", "unclassified", "residential", "living_street", "road",
              "service", "busway"}
BODY_MATERIALS = {"road_asphalt_2lane", "m_dirt_road"}

level = load_level(ZIP, load_terrain=False)
meta = json.loads(level.zf.read(level.base + "mapng.json"))
B, SIZE = meta["bounds"], float(meta["sizeMeters"])


def to_ll(x, y):
    return [B["west"] + (x / SIZE + 0.5) * (B["east"] - B["west"]), B["north"] - (0.5 - y / SIZE) * (B["north"] - B["south"])]


def to_xy(lon, lat):
    return level.project(lat, lon)


def geom_xy(g):
    return shapely.transform(g, lambda a: np.array([to_xy(lo, la) for lo, la in a]))


# ---- MapNG side ----------------------------------------------------------------------------------------------
segs, _, _ = level_kerb_faces(level)
raw = level.zf.read(level.base + "art/terrains/terrain.ter")
tsize = struct.unpack("<I", raw[1:5])[0]
layer = np.frombuffer(raw, dtype="u1", count=tsize * tsize, offset=5 + 2 * tsize * tsize).reshape(tsize, tsize)
names_raw = raw[5 + 3 * tsize * tsize:]
count = struct.unpack("<I", names_raw[:4])[0]
mats, p = [], 4
for _ in range(count):
    n = names_raw[p]; mats.append(names_raw[p + 1:p + 1 + n].decode()); p += 1 + n
ASPHALT = mats.index("asphalt")
tb = next(o for o in level.objects if o.get("class") == "TerrainBlock")
t_origin = tb.get("position", [0, 0, 0])
t_sq = float(tb.get("squareSize", 1))

bodies, ai_roads, mapng_lines = [], [], []
for rd in level.roads:
    pts = dedupe_points(rd.xy)
    if len(pts) < 2:
        continue
    w = float(np.median(rd.nodes[:, 3]))
    if rd.material in BODY_MATERIALS and not re.match(r"^dr_(footway|path|cycleway|steps|pedestrian|bridleway)", rd.name):
        bodies.append((rd, LineString(pts), w))
    elif rd.is_ai and rd.material == "road_invisible":
        ai_roads.append((rd, LineString(pts), w))
    elif rd.name.startswith(("jm_stopline", "jm_giveway")) and not rd.name.startswith("jm_giveway_triangle"):
        mapng_lines.append((rd, LineString(pts), w))

# ---- OSM (the osm2streets input) ----------------------------------------------------------------------------
tree = ET.parse(OSM).getroot()
node_xy = {int(n.get("id")): to_xy(float(n.get("lon")), float(n.get("lat"))) for n in tree.iter("node")}
osm_ways = {}
for w in tree.iter("way"):
    tags = {t.get("k"): t.get("v") for t in w.iter("tag")}
    refs = [int(nd.get("ref")) for nd in w.iter("nd")]
    osm_ways[int(w.get("id"))] = (tags, refs)
arms = defaultdict(int)
for tags, refs in osm_ways.values():
    if tags.get("highway") not in VEHICLE_HW:
        continue
    for i, r in enumerate(refs):
        arms[r] += (i > 0) + (i < len(refs) - 1)
dfi = json.loads(DFI.read_text())["ways"]


def raster(geoms, cx, cy, r):
    """Boolean mask (rows north to south) of the union of polygons in the window."""
    n = int(2 * r * S)
    img = Image.new("1", (n, n), 0)
    d = ImageDraw.Draw(img)
    for g in geoms:
        for p in getattr(g, "geoms", [g]):
            if p.is_empty or p.geom_type != "Polygon":
                continue
            d.polygon([((x - cx + r) * S, (cy + r - y) * S) for x, y in p.exterior.coords], fill=1)
            for h in p.interiors:
                d.polygon([((x - cx + r) * S, (cy + r - y) * S) for x, y in h.coords], fill=0)
    return np.array(img, dtype=bool)


def terrain_asphalt(cx, cy, r):
    n = int(2 * r * S)
    ys, xs = np.mgrid[0:n, 0:n]
    wx = cx - r + (xs + 0.5) / S
    wy = cy + r - (ys + 0.5) / S
    j = np.floor((wx - t_origin[0]) / t_sq).astype(int)
    i = np.floor((wy - t_origin[1]) / t_sq).astype(int)
    ok = (i >= 0) & (j >= 0) & (i < tsize) & (j < tsize)
    out = np.zeros((n, n), bool)
    out[ok] = layer[i[ok], j[ok]] == ASPHALT
    return out


def nearest_body_width(pt):
    best = (1e9, None)
    for rd, ls, w in bodies:
        d = ls.distance(pt)
        if d < best[0]:
            k = int(np.argmin(np.hypot(*(rd.nodes[:, :2] - [pt.x, pt.y]).T)))
            best = (d, float(rd.nodes[k, 3]))
    return best


def draw(cx, cy, r, layers, title, path):
    n = int(2 * r * S)
    img = Image.new("RGBA", (n, n), (232, 238, 224, 255))
    for kind, data, col in layers:
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        if kind == "mask":
            a = np.zeros((n, n, 4), np.uint8); a[data] = col
            lay = Image.fromarray(a, "RGBA")
        else:
            for g, width in data:
                for p in getattr(g, "geoms", [g]):
                    if p.is_empty:
                        continue
                    if p.geom_type == "Polygon":
                        if kind == "fill":
                            d.polygon([((x - cx + r) * S, (cy + r - y) * S) for x, y in p.exterior.coords], fill=col)
                        else:
                            d.line([((x - cx + r) * S, (cy + r - y) * S) for x, y in p.exterior.coords], fill=col, width=width)
                    elif p.geom_type == "LineString":
                        d.line([((x - cx + r) * S, (cy + r - y) * S) for x, y in p.coords], fill=col, width=width)
        img = Image.alpha_composite(img, lay)
    d = ImageDraw.Draw(img)
    for i, t in enumerate(title):
        d.text((6, 6 + 13 * i), t, fill=(0, 0, 0, 255))
    img.convert("RGB").save(path)
    return img.convert("RGB")


results = {}
for name, J in JUNCTIONS.items():
    (cx, cy), r = J["c"], J["r"]
    win = box(cx - r, cy - r, cx + r, cy + r)
    zone = Point(cx, cy).buffer(ZONE_M)
    # osm2streets run, clipped a little wider than the window so arms are not cut at the frame
    m = r + 40
    ring = [to_ll(cx - m, cy - m), to_ll(cx + m, cy - m), to_ll(cx + m, cy + m), to_ll(cx - m, cy + m), to_ll(cx - m, cy - m)]
    bpath = OUT / f"{name}_boundary.geojson"
    bpath.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}}]}))
    runs = {}
    for mode in ("std", "dual"):
        pre = OUT / f"{name}_{mode}"
        res = subprocess.run([str(DRIVER), str(OSM), str(bpath), str(pre), mode], capture_output=True, text=True)
        runs[mode] = {"ok": res.returncode == 0, "stdout": res.stdout.strip()[-300:], "stderr": res.stderr.strip()[-600:]}
    def o2s_side(mode):
        pre = OUT / f"{name}_{mode}"
        plain = json.loads(Path(f"{pre}_plain.geojson").read_text())["features"]
        lanes = json.loads(Path(f"{pre}_lanes.geojson").read_text())["features"]
        lmarks = json.loads(Path(f"{pre}_lane_markings.geojson").read_text())["features"]
        road_lanes = defaultdict(list)
        for f in lanes:
            road_lanes[f["properties"]["road"]].append(f)
        veh_roads = {rid for rid, fs in road_lanes.items() if any(f["properties"]["type"] in CARRIAGEWAY - {"Shoulder", "Parking"} for f in fs)}
        roads = {f["properties"]["id"]: f for f in plain if f["properties"]["type"] == "road"}
        inters = [f for f in plain if f["properties"]["type"] == "intersection"]
        veh_inter = [f for f in inters if any((rf["properties"]["src_i"] == f["properties"]["id"] or rf["properties"]["dst_i"] == f["properties"]["id"])
                                              for rid, rf in roads.items() if rid in veh_roads)]
        o2s_inter_polys = [geom_xy(shape(f["geometry"])) for f in veh_inter]
        o2s_lane_polys = [geom_xy(shape(f["geometry"])) for f in lanes if f["properties"]["type"] in CARRIAGEWAY]
        o2s_walk_polys = [geom_xy(shape(f["geometry"])) for f in lanes if f["properties"]["type"] in WALK]
        o2s_stops = [geom_xy(shape(f["geometry"])) for f in lmarks if f["properties"]["type"] == "vehicle stop line"]
        o2s_lines = [geom_xy(shape(f["geometry"])) for f in lmarks if f["properties"]["type"] in ("center line", "lane separator")]
        return veh_inter, o2s_inter_polys, o2s_lane_polys, o2s_walk_polys, o2s_stops, o2s_lines

    sides = {mode: o2s_side(mode) for mode in ("std", "dual")}
    veh_inter, o2s_inter_polys, o2s_lane_polys, o2s_walk_polys, o2s_stops, o2s_lines = sides["std"]
    roads = {f['properties']['id']: f for f in json.loads(Path(f"{OUT / (name + '_std')}_plain.geojson").read_text())['features'] if f['properties']['type'] == 'road'}
    road_lanes = defaultdict(list)
    for f in json.loads(Path(f"{OUT / (name + '_std')}_lanes.geojson").read_text())['features']:
        road_lanes[f['properties']['road']].append(f)

    # ---- areas on a 0.25 m raster
    m_dec = raster([ls.buffer(w / 2, cap_style="flat", join_style="round") for rd, ls, w in bodies if ls.intersects(win)], cx, cy, r)
    m_ter = terrain_asphalt(cx, cy, r)
    m_paved = m_dec | m_ter
    o_int = raster(o2s_inter_polys, cx, cy, r)
    o_lane = raster(o2s_lane_polys, cx, cy, r)
    o_walk = raster(o2s_walk_polys, cx, cy, r)
    o_paved = o_int | o_lane
    px = 1.0 / (S * S)
    n_px = m_dec.shape[0]
    yy, xx = np.mgrid[0:n_px, 0:n_px]
    Z = np.hypot(cx - r + (xx + 0.5) / S - cx, cy + r - (yy + 0.5) / S - cy) <= ZONE_M   # junction zone
    both = (m_paved & o_paved & Z).sum() * px
    union = ((m_paved | o_paved) & Z).sum() * px

    def zone_stats(inter_polys, lane_polys, inters):
        zi = [(f, g) for f, g in zip(inters, inter_polys) if g.intersects(zone)]
        op = raster(inter_polys, cx, cy, r) | raster(lane_polys, cx, cy, r)
        k = defaultdict(int)
        for f, g in zi:
            k[f"{f['properties']['intersection_kind']}/{f['properties']['control']}"] += 1
        return {"intersections_in_zone": len(zi), "kinds": dict(k),
                "osm_nodes_per_intersection": sorted((len(f["properties"]["osm_node_ids"]) for f, g in zi), reverse=True),
                "paved_zone_m2": round((op & Z).sum() * px), "covers_mapng_paved_zone": round((op & m_paved & Z).sum() / max(1, (m_paved & Z).sum()), 3),
                "covers_mapng_decals_zone": round((op & m_dec & Z).sum() / max(1, (m_dec & Z).sum()), 3)}
    # kerb-bounded paving: MapNG paving (decals or asphalt terrain) split by its kerb faces; keep the pieces that hold an
    # OSM junction node of the zone. That is the surface a car can reach from the junction without crossing a kerb.
    kerb_sel = ((segs[:, :, 0].min(1) < cx + r) & (segs[:, :, 0].max(1) > cx - r) & (segs[:, :, 1].min(1) < cy + r) & (segs[:, :, 1].max(1) > cy - r))
    kimg = Image.new("1", (n_px, n_px), 0); kd = ImageDraw.Draw(kimg)
    for sg in segs[kerb_sel]:
        kd.line([((x - cx + r) * S, (cy + r - y) * S) for x, y in sg], fill=1, width=2)
    kerb_px = np.array(kimg, dtype=bool)
    lab, _ = ndimage.label(m_paved & ~kerb_px)
    seeds = set()
    for nid, a in arms.items():
        if a >= 3 and nid in node_xy and zone.contains(Point(node_xy[nid])):
            x, y = node_xy[nid]
            i, j = int((cy + r - y) * S), int((x - cx + r) * S)
            win_lab = lab[max(0, i - 4):i + 5, max(0, j - 4):j + 5]
            seeds.update(int(v) for v in np.unique(win_lab) if v)
    K = np.isin(lab, list(seeds)) & Z if seeds else np.zeros_like(Z)
    kerbed = {"kerbed_paving_zone_m2": round(K.sum() * px),
              "mapng_paving_outside_it_zone_m2": round((m_paved & ~K & Z).sum() * px)}

    def kerbed_cover(inter_polys, lane_polys):
        op = raster(inter_polys, cx, cy, r) | raster(lane_polys, cx, cy, r)
        return {"o2s_covers_kerbed": round((op & K).sum() / max(1, K.sum()), 3),
                "kerbed_not_covered_m2": round((K & ~op).sum() * px),
                "o2s_outside_kerbed_zone_m2": round((op & ~K & Z).sum() * px)}
    kerbed["std"] = kerbed_cover(o2s_inter_polys, o2s_lane_polys)
    kerbed["dual"] = kerbed_cover(sides["dual"][1], sides["dual"][2])
    gap_mask = K & ~(o_int | o_lane)
    dual_stats = zone_stats(sides["dual"][1], sides["dual"][2], sides["dual"][0])
    std_stats = zone_stats(o2s_inter_polys, o2s_lane_polys, veh_inter)
    overlap_dec = 0.0
    pieces = [ls.buffer(w / 2, cap_style="flat", join_style="round").intersection(win) for rd, ls, w in bodies if ls.intersects(win)]
    if pieces:
        overlap_dec = sum(p.area for p in pieces) - shapely.unary_union(pieces).area

    # ---- junction topology in the zone
    osm_junction_nodes = [nid for nid, a in arms.items() if a >= 3 and nid in node_xy and zone.contains(Point(node_xy[nid]))]
    zone_inters = [(f, g) for f, g in zip(veh_inter, o2s_inter_polys) if g.intersects(zone)]
    kinds = defaultdict(int)
    for f, g in zone_inters:
        kinds[f"{f['properties']['intersection_kind']}/{f['properties']['control']}"] += 1
    merged = sorted((len(f["properties"]["osm_node_ids"]) for f, g in zone_inters), reverse=True)

    # ---- stop and give-way lines: each MapNG line against the nearest osm2streets vehicle stop line
    line_cmp = []
    for rd, ls, w in mapng_lines:
        if not ls.intersects(win):
            continue
        mid = ls.interpolate(0.5, normalized=True)
        near = min((g.centroid.distance(mid) for g in o2s_stops), default=None)
        line_cmp.append({"name": rd.name, "kind": "giveway" if rd.name.startswith("jm_giveway") else "stop/signal",
                         "x": round(mid.x, 1), "y": round(mid.y, 1),
                         "o2s_nearest_stop_m": None if near is None else round(near, 1)})
    o2s_stop_in_win = [g for g in o2s_stops if g.intersects(win)]
    # an osm2streets stop line counts as "in the junction" if its centre lies in MapNG's paved area of another road:
    # measured simply as inside any osm2streets intersection polygon
    stops_in_inter = sum(1 for g in o2s_stop_in_win if any(ip.contains(g.centroid) for ip in o2s_inter_polys))

    # ---- arm widths against DfI (one sample per DfI way crossing the 20..r m annulus, 30 m out where possible)
    widths = []
    for wid, (tags, refs) in osm_ways.items():
        d = dfi.get(str(wid))
        if not d or d.get("tier") not in ("high", "medium") or tags.get("highway") not in VEHICLE_HW:
            continue
        pts = [node_xy[r_] for r_ in refs if r_ in node_xy]
        if len(pts) < 2:
            continue
        ls = LineString(pts)
        ring30 = Point(cx, cy).buffer(min(30.0, r - 5)).exterior
        hit = ls.intersection(ring30)
        if hit.is_empty:
            continue
        pt = hit if hit.geom_type == "Point" else list(hit.geoms)[0]
        dm, mw = nearest_body_width(pt)
        o2s_w = None
        for rid, rf in roads.items():
            if wid in rf["properties"]["osm_way_ids"] and rid in road_lanes:
                rpoly = geom_xy(shape(rf["geometry"]))
                if rpoly.distance(pt) < 3.0:
                    o2s_w = sum(f["properties"]["width"] for f in road_lanes[rid] if f["properties"]["type"] in CARRIAGEWAY)
                    break
        widths.append({"way": wid, "name": tags.get("name"), "dfi_m": d["width_m"],
                       "mapng_m": None if dm > 3.0 else round(mw, 2), "o2s_m": None if o2s_w is None else round(o2s_w, 2)})

    results[name] = {
        "label": J["label"], "centre": [cx, cy], "half_m": r, "runs": runs,
        "osm_junction_nodes_in_zone": len(osm_junction_nodes),
        "o2s_intersections_in_zone": len(zone_inters), "o2s_kinds": dict(kinds), "o2s_osm_nodes_per_intersection": merged,
        "mapng_decal_pieces": sum(1 for rd, ls, w in bodies if ls.intersects(win)),
        "mapng_decal_overlap_m2": round(overlap_dec),
        "zone_area_m2": {"zone_radius_m": ZONE_M, "mapng_decals": round((m_dec & Z).sum() * px),
                    "mapng_decals_or_asphalt_terrain": round((m_paved & Z).sum() * px),
                    "o2s_carriageway_and_junctions": round((o_paved & Z).sum() * px), "o2s_junction_polygons": round((o_int & Z).sum() * px),
                    "o2s_walk_lanes": round((o_walk & Z).sum() * px),
                    "both": round(both), "only_mapng": round((m_paved & ~o_paved & Z).sum() * px),
                    "only_o2s": round((o_paved & ~m_paved & Z).sum() * px), "iou": round(both / union, 3) if union else None},
        "o2s_std": std_stats, "o2s_dual": dual_stats, "kerbed": kerbed,
        "lines": {"mapng_junction_lines": len(line_cmp), "o2s_stop_lines": len(o2s_stop_in_win),
                  "o2s_stop_lines_inside_a_junction_polygon": stops_in_inter, "pairs": line_cmp},
        "widths_vs_dfi": widths,
    }

    # ---- pictures
    kerbm = ((segs[:, :, 0].min(1) < cx + r) & (segs[:, :, 0].max(1) > cx - r) & (segs[:, :, 1].min(1) < cy + r) & (segs[:, :, 1].max(1) > cy - r))
    kerbs = [(LineString(s), 2) for s in segs[kerbm]]
    osm_lines = [(LineString([node_xy[r_] for r_ in refs if r_ in node_xy]), 1) for tags, refs in osm_ways.values()
                 if tags.get("highway") in VEHICLE_HW and len([r_ for r_ in refs if r_ in node_xy]) > 1]
    t1 = f"{J['label']}  centre ({cx},{cy})  {2*r} m square, 4 px/m"
    before = draw(cx, cy, r, [
        ("mask", m_ter, (150, 150, 150, 120)),
        ("fill", [(ls.buffer(w / 2, cap_style="flat", join_style="round").intersection(win), 1) for rd, ls, w in bodies if ls.intersects(win)], (70, 72, 76, 90)),
        ("line", [(ls, max(2, int(w * S))) for rd, ls, w in mapng_lines if ls.intersects(win)], (255, 255, 255, 255)),
        ("line", kerbs, (208, 48, 42, 255)),
        ("line", [(ls, 1) for rd, ls, w in ai_roads], (42, 127, 255, 255)),
        ("line", osm_lines, (0, 150, 70, 255)),
    ], [f"BEFORE: MapNG ({ZIP.parent.name})", t1, "light grey: asphalt-painted terrain  dark grey: road decals (darker = overlap)",
        "white: Give Way / Stop lines  red: kerb faces  blue: AI lanes  green: OSM"], OUT / f"{name}_before.png")
    after = draw(cx, cy, r, [
        ("mask", gap_mask, (200, 0, 160, 110)),
        ("fill", [(g, 1) for g in o2s_walk_polys], (205, 190, 160, 160)),
        ("fill", [(g, 1) for g in o2s_lane_polys], (70, 72, 76, 120)),
        ("fill", [(g, 1) for g in o2s_inter_polys], (240, 140, 30, 140)),
        ("line", [(g, 1) for g in o2s_inter_polys], (150, 70, 0, 255)),
        ("line", [(g.exterior, 1) for g in o2s_lines if g.geom_type == "Polygon"], (255, 255, 255, 200)),
        ("fill", [(g, 1) for g in o2s_stops], (255, 255, 255, 255)),
        ("line", kerbs, (208, 48, 42, 160)),
        ("line", osm_lines, (0, 150, 70, 255)),
    ], ["AFTER: osm2streets fc119c47, standard transforms, same pinned OSM", t1,
        "orange: junction polygons  dark grey: carriageway lanes  tan: footway lanes",
        "white: lane lines and stop lines  red: MapNG kerb faces (reference)  green: OSM",
        "magenta: MapNG paving inside its kerbs (45 m zone) that osm2streets leaves unpaved"], OUT / f"{name}_after.png")
    dv = sides["dual"]
    draw(cx, cy, r, [
        ("fill", [(g, 1) for g in dv[3]], (205, 190, 160, 160)),
        ("fill", [(g, 1) for g in dv[2]], (70, 72, 76, 120)),
        ("fill", [(g, 1) for g in dv[1]], (240, 140, 30, 140)),
        ("line", [(g, 1) for g in dv[1]], (150, 70, 0, 255)),
        ("fill", [(g, 1) for g in dv[4]], (255, 255, 255, 255)),
        ("line", kerbs, (208, 48, 42, 160)),
        ("line", osm_lines, (0, 150, 70, 255)),
    ], ["AFTER (variant): osm2streets fc119c47, dual carriageway experiment", t1,
        "orange: junction polygons  dark grey: carriageway lanes  tan: footway lanes",
        "white: stop lines  red: MapNG kerb faces (reference)  green: OSM"], OUT / f"{name}_after_dual.png")
    pair = Image.new("RGB", (before.width * 2 + 10, before.height), (255, 255, 255))
    pair.paste(before, (0, 0)); pair.paste(after, (before.width + 10, 0))
    pair.save(OUT / f"{name}_pair.png")
    print(name, json.dumps({k: results[name][k] for k in ("osm_junction_nodes_in_zone", "o2s_std", "o2s_dual", "kerbed",
                                                          "mapng_decal_overlap_m2", "zone_area_m2")}))

(OUT / "results.json").write_text(json.dumps(results, indent=1))
