"""T-409 frame check: can a driver read each UK sign kind from 20 m, in the game?

    plan     read the level zip, pick up to N placed signs per face, work out where the car stands 20 m back (no game)
    install  copy a level zip over the QA profile's belfast_slice.zip (the original is backed up; `restore` puts it back)
    capture  start the game (tools/gamectl.py, QA profile only), photograph each sign from the driver's seat, stop the game
    judge    with the game closed, ask the local model what each frame's signs say; per-kind pass counts
             (--zoom: the same question on an 8x enlarged crop round the sign, where the camera pose says it is)
    restore  put the QA profile's original zip back

    uv run --no-project --python 3.12 --with numpy --with shapely --with pillow --with requests --with pyyaml python qa/sign_frames.py plan --zip Z --osm O

Every frame is one placed sign: the car in its lane `--back` m back along the road the sign serves, facing along the road, the
camera the Covet's driver camera at default FOV and resolution, noon, the clock stopped. The model sees the whole frame and is not
told which sign to look for. A frame passes when the sign the map placed is among the signs the model names (a speed sign also needs
the right number). Frames, manifests and results stay under H:\\BelfastData\\signs\\frames\\ (never in git).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import shutil
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

OUT_ROOT = Path(r"H:\BelfastData\signs\frames")
QA_MODS = Path(r"H:\BeamNG-QA\profile\current\mods")
QA_ZIP = QA_MODS / "belfast_slice.zip"
BACKUP_DIR = Path(r"H:\BelfastData\signs\qa_backup")
DEFAULT_ZIP = Path(r"H:\BelfastData\mapng\t409\belfast_slice.zip")
DEFAULT_OSM = Path(r"H:\BelfastData\mapng\areas\t413_slice\osm.json")
BACK_M = 20.0
PER_FACE = 2
LANE_OFFSET_TWO_WAY = 1.6       # m left of the OSM centre line
LANE_OFFSET_ONE_WAY = 0.9
MAX_BEARING_DEG = 22.0          # the sign must lie this close to straight ahead of the car (the camera looks along the road)
MAX_BEND_DEG = 20.0             # the road between car and sign turns no more than this
MIN_SEPARATION_M = 30.0
OVERALL_TIMEOUT_S = 1800.0

# what each face means, as the model is asked to name it: (kind, speed in mph or 0)
TRUTH = {
    "stop_601_1": ("stop", 0), "give_way_602": ("give_way", 0), "no_entry_616": ("no_entry", 0), "one_way_652": ("one_way", 0),
    "roundabout_510": ("roundabout_ahead", 0), "bend_right_512": ("bend_right", 0), "bend_left_512": ("bend_left", 0),
    "double_bend_left_513": ("double_bend_left", 0), "double_bend_right_513": ("double_bend_right", 0),
    "road_humps_557_1": ("road_humps", 0),
}
for _v in (20, 30, 40, 50, 60):
    TRUTH[f"speed_{_v}"] = ("speed_limit", _v)
KINDS = ["stop", "give_way", "no_entry", "one_way", "speed_limit", "roundabout_ahead", "bend_left", "bend_right",
         "double_bend_left", "double_bend_right", "road_humps", "other_sign"]

SCHEMA = {
    "type": "object",
    "properties": {
        "signs": {"type": "array", "items": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": KINDS},
                           "speed_mph": {"type": "integer", "minimum": 0, "maximum": 99},
                           "text": {"type": "string"}},
            "required": ["kind", "speed_mph", "text"], "additionalProperties": False}},
        "no_sign_visible": {"type": "boolean"},
    },
    "required": ["signs", "no_sign_visible"],
    "additionalProperties": False,
}

PROMPT = (
    "This picture is a driver's-eye view from a car in the UK (traffic keeps left), taken from inside the car. Ignore the car "
    "interior, the sky and the road paint. Look for road signs standing beside the road ahead and say what each one shows. "
    "List every road sign you can make out, one entry each, with `kind`:\n"
    "- stop: a red octagon reading STOP\n"
    "- give_way: a white triangle with a red border pointing downwards\n"
    "- no_entry: a red disc with a white horizontal bar\n"
    "- one_way: a blue rectangular sign with a white arrow (UK diagram 652 carries the arrow only, no words)\n"
    "- speed_limit: a white disc with a red ring and a number (put the number in speed_mph)\n"
    "- roundabout_ahead: a triangle with a red border and three arrows round a circle\n"
    "- bend_left / bend_right: a triangle with a red border and a single bent line\n"
    "- double_bend_left / double_bend_right: a triangle with a red border and an S-shaped line, first bend left or right\n"
    "- road_humps: a triangle with a red border and humps in the road, sometimes with a small plate under it\n"
    "- other_sign: any other road sign\n"
    "speed_mph is 0 for every kind but speed_limit. `text` is a few words: the colours, shape and any writing you can read. "
    "If you cannot make out any sign, return an empty list and set no_sign_visible to true. Do not guess signs you cannot see."
)


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------------------- plan (no game)

def face_of(shape: str) -> str:
    m = re.fullmatch(r"uk_sign_(.+)_cubewood\.dae", shape)
    return m.group(1) if m else shape


def _heading_deg(dx: float, dy: float) -> float:
    return (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0


def walk_back(ways, lines, tree, i: int, at: float, sgn: float, dist: float, step: float = 2.0):
    """The road traffic follows to reach arc position `at` of way `i` (travelling in sense `sgn` along it): the points from `dist` m back
    to there, in travel order, one every `step` m. At the start of a way it carries on into the way that joins there and turns least
    (one-way ways only in their permitted direction). None when the road does not run that far."""
    from static_checks import signs as S
    from shapely.geometry import Point
    back: list[tuple[float, float]] = []            # nearest the sign first
    remaining, cur, pos, s = dist, i, at, sgn
    for _ in range(12):
        ln = lines[cur]
        room = pos if s > 0 else ln.length - pos
        take = min(remaining, room)
        n = max(1, int(math.ceil(take / step)))
        for k in range(n + 1):
            q = ln.interpolate(pos - s * take * k / n)
            if not back or (q.x, q.y) != back[-1]:
                back.append((q.x, q.y))
        remaining -= take
        if remaining <= 1e-6:
            return list(reversed(back))
        end_arc = 0.0 if s > 0 else ln.length
        pt = ln.interpolate(end_arc)
        inner_c = ln.interpolate(max(0.0, min(ln.length, end_arc + s * 1.0)))
        a, b = pt, inner_c
        tcur = np.array([b.x - a.x, b.y - a.y])                  # travel direction arriving at the junction point
        tcur = tcur / np.hypot(*tcur) if np.hypot(*tcur) > 1e-9 else tcur
        best = None
        for j in tree.query(Point(pt.x, pt.y).buffer(1.0)):
            if j == cur:
                continue
            lj = lines[j]
            for arc, sj in ((0.0, -1.0), (lj.length, 1.0)):      # arriving at its end travels +, at its start travels -
                if lj.interpolate(arc).distance(pt) > 1.0:
                    continue
                ow = S._oneway(ways[j].tags)
                if ow and ow != sj:
                    continue
                inner = lj.interpolate(max(0.0, min(lj.length, arc - sj * 1.0)))
                v = np.array([lj.interpolate(arc).x - inner.x, lj.interpolate(arc).y - inner.y])
                if np.hypot(*v) < 1e-9:
                    continue
                v /= np.hypot(*v)
                d = float(np.dot(v, tcur))
                if d > 0.5 and (best is None or d > best[0]):
                    best = (d, j, arc, sj)
        if best is None:
            return None
        _, cur, pos, s = best
    return None


def plan(zip_path: Path, osm_path: Path, per_face: int = PER_FACE, back_m: float = BACK_M, only: set[str] | None = None) -> dict:
    from static_checks import signs as S
    from static_checks.level import load_level
    lv = load_level(zip_path, osm_path, load_terrain=False)
    placed = S.placed_signs(lv)
    by_name = {o.get("name"): o for o in lv.objects}
    ways, lines, tree = S.road_network(lv)
    plates = np.array([[s["x"], s["y"]] for s in placed]) if placed else np.zeros((0, 2))
    cands_by_face: dict[str, list[dict]] = defaultdict(list)
    dropped = Counter()
    for s in placed:
        face = face_of(s["shape"])
        if only and face not in only:
            continue
        if face not in TRUTH:
            dropped[f"{face}: no ground truth label"] += 1
            continue
        if s["normal"] is None:
            dropped[f"{face}: no rotation"] += 1
            continue
        idx = int(s["name"].rsplit("_", 1)[1])
        post = by_name.get(f"sign_post_{idx}")
        ground_z = (post["position"][2] + 0.3) if post else by_name[s["name"]]["position"][2] - 2.3
        # the road the traffic that reads the sign drives on: the nearest way it may legally use in that direction
        chosen = None
        for c in S.serving_candidates(s, ways, lines, tree, 15.0, 30.0):
            ow = S._oneway(ways[c["i"]].tags)
            if ow and float(np.dot(c["t"], S._way_direction(lines[c["i"]], ways[c["i"]], c["c"]) * ow)) <= 0:
                continue
            chosen = (c, ow)
            break
        if not chosen:
            dropped[f"{face}: no road for its traffic"] += 1
            continue
        c, ow = chosen
        ln = lines[c["i"]]
        at = ln.project(c["c"])
        along = S._way_direction(ln, ways[c["i"]], c["c"])
        sgn = 1.0 if float(np.dot(c["t"], along)) >= 0 else -1.0
        path = walk_back(ways, lines, tree, c["i"], at, sgn, back_m)
        if path is None:
            dropped[f"{face}: no road for {back_m:g} m behind the sign"] += 1
            continue
        pts = np.array(path)                        # in travel order, from 20 m back to the sign
        t = pts[1] - pts[0]
        t /= np.hypot(*t)
        left = np.array([-t[1], t[0]])
        off = LANE_OFFSET_ONE_WAY if ow else LANE_OFFSET_TWO_WAY
        car = pts[0] + left * off
        segs = np.diff(pts, axis=0)
        segs = segs / np.maximum(np.hypot(segs[:, 0], segs[:, 1]), 1e-9)[:, None]
        bend = float(np.degrees(np.arccos(np.clip(segs @ t, -1, 1))).max())
        to_sign = np.array([s["x"], s["y"]]) - car
        dist = float(np.hypot(*to_sign))
        bearing = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(to_sign / dist, t))))))
        near = int(np.sum(np.hypot(*(plates - np.array([s["x"], s["y"]])).T) < 40.0)) - 1
        score = bearing + bend + 3.0 * near
        if bearing > MAX_BEARING_DEG or bend > MAX_BEND_DEG:
            dropped[f"{face}: off the line of sight (bearing {bearing:.0f}, bend {bend:.0f})"] += 1
            continue
        cands_by_face[face].append({
            "id": f"{face}__{s['name']}", "route": face, "junction_id": s["name"], "distance_m": back_m,
            "intended": {"x": round(float(car[0]), 2), "y": round(float(car[1]), 2), "z": round(float(ground_z), 2),
                         "dir_x": round(float(t[0]), 4), "dir_y": round(float(t[1]), 4), "heading_deg": round(_heading_deg(*t), 1)},
            "sign": {"name": s["name"], "face": face, "x": round(s["x"], 2), "y": round(s["y"], 2),
                     "expected_kind": TRUTH[face][0], "expected_speed_mph": TRUTH[face][1],
                     "way": ways[c["i"]].id, "highway": ways[c["i"]].tags.get("highway"), "one_way": bool(ow)},
            "plan": {"distance_to_sign_m": round(dist, 1), "bearing_deg": round(bearing, 1), "bend_deg": round(bend, 1),
                     "other_plates_within_40m": near, "score": round(score, 1)},
        })
    shots, available = [], {}
    for face, cs in sorted(cands_by_face.items()):
        cs.sort(key=lambda d: d["plan"]["score"])
        available[face] = len(cs)
        chosen: list[dict] = []
        for cnd in cs:
            if all(math.hypot(cnd["sign"]["x"] - o["sign"]["x"], cnd["sign"]["y"] - o["sign"]["y"]) >= MIN_SEPARATION_M for o in chosen):
                chosen.append(cnd)
            if len(chosen) >= per_face:
                break
        shots += chosen
    faces_placed = Counter(face_of(s["shape"]) for s in placed)
    return {"zip": str(zip_path), "zip_sha256": hashlib.sha256(Path(zip_path).read_bytes()).hexdigest(), "osm": str(osm_path),
            "back_m": back_m, "faces_placed": dict(sorted(faces_placed.items())), "usable_per_face": available,
            "dropped": dict(dropped), "shots": shots}


def cmd_plan(a) -> int:
    doc = plan(Path(a.zip), Path(a.osm), a.per_face, a.back, set(a.only.split(",")) if a.only else None)
    out = Path(a.out) if a.out else OUT_ROOT / "plan.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    per = Counter(s["route"] for s in doc["shots"])
    log(json.dumps({"out": str(out), "placed": doc["faces_placed"], "usable": doc["usable_per_face"], "planned": dict(per),
                    "dropped": doc["dropped"]}, indent=1))
    return 0


# ------------------------------------------------------------------------------- QA profile zip

def cmd_install(a) -> int:
    src = Path(a.zip)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    keep = BACKUP_DIR / "belfast_slice.orig.zip"
    if not keep.exists():
        shutil.copy2(QA_ZIP, keep)
        log(f"backed up {QA_ZIP} -> {keep}")
    db = QA_MODS / "db.json"
    if db.exists() and not (BACKUP_DIR / "db.orig.json").exists():
        shutil.copy2(db, BACKUP_DIR / "db.orig.json")
    shutil.copy2(src, QA_ZIP)
    log(f"installed {src} sha256 {hashlib.sha256(QA_ZIP.read_bytes()).hexdigest()}")
    return 0


def cmd_restore(a) -> int:
    keep = BACKUP_DIR / "belfast_slice.orig.zip"
    if not keep.exists():
        log("no backup to restore")
        return 1
    shutil.copy2(keep, QA_ZIP)
    dbk = BACKUP_DIR / "db.orig.json"
    if dbk.exists():
        shutil.copy2(dbk, QA_MODS / "db.json")
    log(f"restored {QA_ZIP} sha256 {hashlib.sha256(QA_ZIP.read_bytes()).hexdigest()}")
    return 0


# ------------------------------------------------------------------------------- capture (game)

def cmd_capture(a) -> int:
    import beamng_mcp
    import drive_suite as ds
    import gamectl
    import junction_sweep as js
    from beamng_mcp import McpError
    plan_doc = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    shots = plan_doc["shots"]
    if a.only:
        keep = set(a.only.split(","))
        shots = [s for s in shots if s["route"] in keep]
    if not shots:
        raise SystemExit("no shots in the plan")
    if gamectl.list_beamng_processes():
        log("BeamNG is already running; not touching it")
        return 2
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    outdir = Path(a.out) if a.out else OUT_ROOT / stamp
    gamectl.check_output_path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    deadline = t0 + OVERALL_TIMEOUT_S
    zsha = hashlib.sha256(QA_ZIP.read_bytes()).hexdigest()
    m: dict = {"tool": "qa/sign_frames.py", "task": "T-409", "level": js.LEVEL, "vehicle": f"{ds.VEHICLE[0]} {ds.VEHICLE[1]}",
               "started": dt.datetime.now().isoformat(timespec="seconds"), "plan": str(a.plan),
               "installed_zip_sha256": zsha, "planned_zip_sha256": plan_doc.get("zip_sha256"), "back_m": plan_doc["back_m"],
               "camera": "driver camera of the Covet (onboard.driver or occupant.*), default FOV, 1280x720",
               "status": "running", "shots": []}
    if zsha != plan_doc.get("zip_sha256"):
        log("warning: the installed zip is not the one the plan was made from")
    js.write_manifest(outdir, m)
    hard = threading.Timer(OVERALL_TIMEOUT_S + 120, lambda: ds.hard_stop(outdir, m))
    hard.daemon = True
    hard.start()
    rc, started = 0, False
    try:
        info = gamectl.cmd_start()
        started = True
        m["game"] = {"launch_to_ready_s": info.get("launch_to_ready_s"), "pid": info.get("pid")}
        loaded = gamectl.cmd_load_level(js.LEVEL, timeout=900)
        m["game"]["load_s"] = loaded.get("load_s")
        state, client = gamectl.require_our_game()
        link = ds.Link(client, deadline)
        m["time_of_day"] = tod = js.fix_time_of_day(link)
        ds.spawn_fresh(link)
        log(f"driver camera: {js.ensure_driver_camera(link)}")
        last_hash = None
        for n, shot in enumerate(shots, 1):
            link.check()
            try:
                rec = js.take_shot(link, shot, outdir, tod, last_hash)
            except (RuntimeError, McpError, beamng_mcp.ToolError, ValueError, KeyError) as e:
                if isinstance(e, ds.GameLost):
                    raise
                log(f"  {shot['id']}: error: {e}")
                m["shots"].append({"id": shot["id"], "route": shot["route"], "sign": shot["sign"], "ok": False, "image": None,
                                   "problems": [f"error: {str(e)[:200]}"]})
                continue
            if rec["image_sha256"]:
                last_hash = hashlib.sha256((outdir / rec["image"]).read_bytes()).hexdigest()
            cam = rec["camera"]
            sx, sy = shot["sign"]["x"], shot["sign"]["y"]
            m["shots"].append({"id": rec["id"], "route": rec["route"], "sign": shot["sign"], "plan": shot["plan"],
                               "image": rec["image"], "ok": rec["ok"], "problems": rec["problems"], "image_stats": rec["image_stats"],
                               "camera": {k: cam[k] for k in ("x", "y", "z", "heading_deg", "pitch_deg", "fov_deg", "mode",
                                                              "height_above_ground_m")},
                               "camera_to_sign_m": round(math.hypot(cam["x"] - sx, cam["y"] - sy), 1)})
            log(f"[{n}/{len(shots)}] {rec['id']}: {'ok' if rec['ok'] else 'FAIL'} {rec['problems'] or ''} "
                f"{m['shots'][-1]['camera_to_sign_m']} m to the sign")
            js.write_manifest(outdir, m)
        m["status"] = "ok"
    except ds.SuiteTimeout:
        m["status"], rc = "timeout", js.EXIT_TIMEOUT
    except gamectl.GamectlError as e:
        m["status"], m["error"], rc = "tool failure", e.message, e.code
        log(f"gamectl: {e.message}")
    except Exception as e:  # noqa: BLE001 - record, stop the game, exit non-zero
        m["status"], m["error"], rc = "tool failure", f"{type(e).__name__}: {e}", 1
        log(f"error: {m['error']}")
    finally:
        hard.cancel()
        stopped = {}
        if started or gamectl.read_state() is not None:
            try:
                stopped = gamectl.cmd_stop()
            except Exception as e:  # noqa: BLE001
                stopped = {"error": str(e)}
                rc = rc or gamectl.EXIT_STOP_FAILED
        end = gamectl.end_state()
        m["game_stopped"] = {"stop": stopped, "end_state": end, "clean": gamectl.end_state_clean(end)}
        if not m["game_stopped"]["clean"]:
            rc = rc or gamectl.EXIT_STOP_FAILED
        if started:
            con = gamectl.log_errors(ignore=js.KNOWN_CONSOLE)
            ours = [l for l in con["errors"] + con["warnings"] if re.search(r"uk_sign|uk_signs_cubewood|sign_(post|[a-z_]+)_\d", str(l))]
            m["console"] = {"log": con["log"], "errors": con["errors"][:50], "warnings": len(con["warnings"]),
                            "warning_lines": [str(l)[:300] for l in con["warnings"][:50]], "ours": [str(l)[:300] for l in ours]}
        m["summary"] = {"planned": len(shots), "taken": len(m["shots"]), "ok": sum(1 for s in m["shots"] if s.get("ok")),
                        "failed": [s["id"] for s in m["shots"] if not s.get("ok")]}
        m["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        m["wall_s"] = round(time.monotonic() - t0, 1)
        js.write_manifest(outdir, m)
    log(json.dumps({"out": str(outdir), "status": m["status"], **m["summary"],
                    "console_errors": len(m.get("console", {}).get("errors", [])),
                    "console_ours": len(m.get("console", {}).get("ours", [])), "game_stopped": m["game_stopped"]["clean"]}, indent=1))
    return rc


# ------------------------------------------------------------------------------- judge (model, game closed)

def frame_passes(expected_kind: str, expected_speed: int, result: dict) -> tuple[bool, str]:
    """(passed, why) for one model answer: the placed sign is among the named signs; a speed sign also has the right number."""
    named = result.get("signs", [])
    for s in named:
        if s["kind"] == expected_kind:
            if expected_kind == "speed_limit" and s["speed_mph"] != expected_speed:
                return False, f"speed limit read as {s['speed_mph']}, placed {expected_speed}"
            return True, "named"
    if not named:
        return False, "no sign named"
    return False, "named " + ", ".join(s["kind"] + (f" {s['speed_mph']}" if s["kind"] == "speed_limit" else "") for s in named)


def summarise(manifest: dict, results: dict) -> dict:
    per: dict[str, Counter] = defaultdict(Counter)
    disagree = []
    for sh in manifest["shots"]:
        r = results["frames"].get(sh["id"])
        face = sh["route"]
        per[face]["frames"] += 1
        if not r or "result" not in r:
            per[face]["no_answer"] += 1
            disagree.append({"id": sh["id"], "why": "no valid answer", "image": sh.get("image")})
            continue
        ok, why = frame_passes(sh["sign"]["expected_kind"], sh["sign"]["expected_speed_mph"], r["result"])
        r["passed"], r["why"] = ok, why
        per[face]["passed" if ok else "failed"] += 1
        if not ok:
            disagree.append({"id": sh["id"], "why": why, "image": sh.get("image"), "model": r["result"]["signs"]})
    return {"per_face": {k: dict(v) for k, v in sorted(per.items())}, "disagreements": disagree}


ZOOM_BOX = (160, 90)            # px of the frame shown to the model, enlarged 8 times to 1280 x 720
FRAME = (1280, 720)


def project(cam: dict, point) -> tuple[float, float] | None:
    """Pixel of a world point in a frame, from the camera pose the capture recorded (vertical FOV, pitch and heading; roll ignored)."""
    h, p = math.radians(cam["heading_deg"]), math.radians(cam["pitch_deg"])
    f = (math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p))
    r = (math.cos(h), -math.sin(h), 0.0)
    u = (r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0])
    d = (point[0] - cam["x"], point[1] - cam["y"], point[2] - cam["z"])
    xf = sum(a * b for a, b in zip(d, f))
    if xf <= 0.1:
        return None
    fy = (FRAME[1] / 2) / math.tan(math.radians(cam["fov_deg"]) / 2)
    return FRAME[0] / 2 + fy * sum(a * b for a, b in zip(d, r)) / xf, FRAME[1] / 2 - fy * sum(a * b for a, b in zip(d, u)) / xf


def plate_centres(zip_path: Path) -> dict[str, tuple[float, float, float]]:
    """name -> (x, y, z of the plate's middle, taking the plate as 1 m tall times its scale) for every TSStatic in the sign group."""
    import zipfile
    out = {}
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if n.endswith("signs/items.level.json"):
                for line in z.read(n).decode("utf-8").splitlines():
                    o = json.loads(line)
                    x, y, zz = o["position"]
                    out[o["name"]] = (x, y, zz + 0.5 * o.get("scale", [1, 1, 1])[2])
    return out


def zoom_frame(image_path: Path, cam: dict, centre) -> "Image.Image | None":
    from PIL import Image
    px = project(cam, centre)
    if px is None:
        return None
    im = Image.open(image_path).convert("RGB")
    w, h = ZOOM_BOX
    x0 = int(min(max(px[0] - w / 2, 0), FRAME[0] - w))
    y0 = int(min(max(px[1] - h / 2, 0), FRAME[1] - h))
    return im.crop((x0, y0, x0 + w, y0 + h)).resize(FRAME, Image.LANCZOS)


def cmd_judge(a) -> int:
    import vlm
    mpath = Path(a.manifest)
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    sdir = mpath.parent
    rpath = sdir / ("sign_results_zoom.json" if a.zoom else "sign_results.json")
    centres = {}
    if a.zoom:
        centres = plate_centres(Path(json.loads(Path(manifest["plan"]).read_text(encoding="utf-8"))["zip"]))
        (sdir / "zoom").mkdir(exist_ok=True)
    results = json.loads(rpath.read_text(encoding="utf-8")) if rpath.exists() and not a.restart else {"frames": {}}
    todo = [s for s in manifest["shots"] if s.get("image") and s["id"] not in results["frames"]]
    log(f"{len(manifest['shots'])} frames, {len(todo)} to judge")
    if todo:
        if vlm.beamng_running():
            log("BeamNG is running; refusing to load the model")
            return 2
        with vlm.session() as ses:
            for i, sh in enumerate(todo, 1):
                try:
                    img = str(sdir / sh["image"])
                    if a.zoom:
                        z = zoom_frame(sdir / sh["image"], sh["camera"], centres[sh["sign"]["name"]])
                        if z is None:
                            raise vlm.VlmError("the sign is behind the camera")
                        z.save(sdir / "zoom" / f"{sh['id']}.png")
                        img = z
                    out = ses.judge(img, SCHEMA, PROMPT, a.reasoning)
                    results["frames"][sh["id"]] = {"result": out["result"], "tokens": out["tokens"], "seconds": out["seconds"]}
                except vlm.VlmError as e:
                    results["frames"][sh["id"]] = {"error": str(e)[:300]}
                r = results["frames"][sh["id"]]
                ok = frame_passes(sh["sign"]["expected_kind"], sh["sign"]["expected_speed_mph"], r["result"])[1] if "result" in r else r["error"]
                log(f"[{i}/{len(todo)}] {sh['id']}: {ok}")
                rpath.write_text(json.dumps(results, indent=1), encoding="utf-8")
    results["summary"] = summarise(manifest, results)
    rpath.write_text(json.dumps(results, indent=1), encoding="utf-8")
    tot = Counter()
    for k, v in results["summary"]["per_face"].items():
        tot.update(v)
        log(f"{k:24s} {v.get('passed', 0)}/{v['frames']} passed")
    log(f"total {tot['passed']}/{tot['frames']} passed; {len(results['summary']['disagreements'])} disagree; results {rpath}")
    for d in results["summary"]["disagreements"]:
        log(f"  DISAGREE {d['id']}: {d['why']}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan")
    s.add_argument("--zip", default=str(DEFAULT_ZIP))
    s.add_argument("--osm", default=str(DEFAULT_OSM))
    s.add_argument("--per-face", type=int, default=PER_FACE)
    s.add_argument("--back", type=float, default=BACK_M)
    s.add_argument("--only")
    s.add_argument("--out")
    s.set_defaults(func=cmd_plan)
    s = sub.add_parser("install")
    s.add_argument("--zip", default=str(DEFAULT_ZIP))
    s.set_defaults(func=cmd_install)
    sub.add_parser("restore").set_defaults(func=cmd_restore)
    s = sub.add_parser("capture")
    s.add_argument("--plan", default=str(OUT_ROOT / "plan.json"))
    s.add_argument("--only")
    s.add_argument("--out")
    s.set_defaults(func=cmd_capture)
    s = sub.add_parser("judge")
    s.add_argument("manifest")
    s.add_argument("--reasoning", default="low")
    s.add_argument("--restart", action="store_true")
    s.add_argument("--zoom", action="store_true", help="show the model an 8x enlarged 160 x 90 px crop round the sign instead of the frame")
    s.set_defaults(func=cmd_judge)
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
