# Static checks, G0 (T-301)

`qa/static_checks/` runs on an exported level zip and the OSM extract it was built from. No game, no model. It writes `findings.json` (source `lint`, the format in `docs/digest.md`), so `qa/digest.py` turns the findings into issue cards.

```powershell
$env:UV_CACHE_DIR='H:\BelfastData\cache\uv'; $env:UV_PYTHON_INSTALL_DIR='H:\BelfastData\uv-python'
uv run --no-project --python 3.12 --with numpy --with shapely python qa/static_checks                    # the Slice, all checks
uv run --no-project --python 3.12 --with numpy --with shapely python qa/static_checks --only steps buildings
uv run --no-project --python 3.12 --with numpy --with shapely --with pytest python -m pytest tests/static_checks -q
```

Options: `--zip` (default `H:\BelfastData\mapng\out\belfast_slice.zip`), `--osm` (default: the file the export read, `H:\BelfastData\mapng\areas\<level>\osm.json`; repoint it at the pinned extract when T-202 lands), `--out-dir` (default `H:\BelfastData\qa\static\<UTC time>`), `--budget` (`config/static_budget.json`), `--game-index`, `--mapng-dir`, `--buildings auto|mesh|osm`, `--no-lint`. Exit code 0 with no `high` finding, 1 otherwise, 2 on bad input. A check that cannot run reports `check-not-run` (medium); it never passes silently.

Needs `node` and a MapNG checkout (`third_party/mapng`, or the main checkout's) only for the linter. Nothing is written under `third_party/`.

## Checks

| Kind | What it checks | How |
|---|---|---|
| `lint-*` | MapNG's own level linter (`scripts/lib/levelLint.mjs`), now with the stock-file check on | `lint_runner.mjs` feeds it our game index; error is `high`, warning `low` |
| `missing-stock-asset`, `missing-stock-material` | Paths and DecalRoad materials that exist neither in the level zip nor in the game (they load as nothing, silently; gap 14) | every asset path in the level's JSON against the game index, with the engine's `.png/.dds/.jpg`, `.dae/.cdae` and `.link` fallbacks. A path the game's own materials reference and the game lacks is only `low` |
| `road-missing` | A public OSM road with no drivable DecalRoad within 6 m for 16 m or more | OSM public ways sampled every 8 m; the last 33 m before the map edge are skipped (MapNG ends roads about 31 m short of it) |
| `road-disconnected` | One OSM network drawn as separate islands | navigation roads (`drivability` above 0) joined where an end is within 3 m of another road; islands over 20 m inside one OSM component are reported. On the Slice this gives 21 islands at 3 m (20 at 12 m); the game's own graph (T-302 dump) has 20 components |
| `oneway-missing`, `oneway-wrong-direction`, `oneway-extra` | OSM one-way ways against the drawn `oneWay` flag and node order (`flipDirection` respected) | samples every 10 m, matched to the nearest parallel navigation road; two-way OSM ways drawn one-way are reported too |
| `road-height` | Road nodes within 0.5 m of the ground (G0) off bridges and tunnels | node height against the terrain in the zip (the road is draped on it). `check_road_height(reference=...)` takes any sampler: pass the LiDAR heights here when T-203 lands. Bridge zones: OSM `bridge` and `tunnel` ways (15 m) and bridge shapes (50 m) |
| `over-budget` | Object counts against `config/static_budget.json` | objects, DecalRoads, statics, building triangles (from the export report), terrain size, zip size. The limits are provisional until T-701 |
| `building-in-lane` | A building standing in the driving lanes, by area (gap 1) | the exported building tiles' collision mesh (`Colmesh`): its walls must stand in the lanes (shrunk by 0.3 m, MapNG's own kerb allowance) with at least 1 m2 and 0.15 m depth; roofs give the area, and a roof that only overhangs is not a hit. This is what the car hits, after MapNG's cut-back, so it works unchanged after T-412. OSM outlines name the building; `--buildings osm` uses the outlines alone |
| `terrain-step` | A step in the ground under the drawn lanes (gap 2) | second difference over 1 m in four directions at every terrain vertex whose whole 1 m stencil (the vertex and both neighbours) lies inside the lanes, so kerbs and banks at the lane edge do not count (changed 14 November 2026; on the T-413 build this gives 100 findings, 23 on navigation roads, against 403 before); over 0.15 m (T-413) is reported, 0.25 m and over is `high`. Merged to the worst per 10 m. Bridges skipped |
| `kerb-height` | A kerb face taller than 0.20 m within 0.5 m of a drivable lane's edge (I-006; I-004 found a 0.40 m face at (131 to 148, 274) that a car's wheel struck) | vertical faces (within 8.6 degrees of vertical) of the sidewalk tiles' `Colmesh`. A face counts when it touches the lane corridor widened by 0.5 m. Its height is its top at each end over the ground a wheel on the nearest lane stands on there: the terrain 0.3 m off the face on the lane's side, the lower side when the face runs across the lane (decals have no collision; a road's decal z is its centreline, which at a side road's mouth or on a cross slope is not the ground at its edge; the decal z where there is no terrain or it is 0.5 m off, a bridge). A face still over the limit is measured again on its parts within 0.5 m of a lane only, so a footway climbing on past a dead end counts where it meets the road's end. Never more than the face itself (the tallest vertical cut through it, not the corner-to-corner extent, which overstates a face on a slope): MapNG sinks every face below the road (a curb 0.10 m, a walkway's edge 0.30 m), so the face's own height is not what a wheel meets (I-005). 0.30 m and over is `high`, one notch lower off the navigation graph. Merged to the worst per 10 m. `check-not-run` when no sidewalk mesh can be read. Limits are in the config dict (`kerb_*`). On the T-413 build: 27 findings (18 on navigation roads), 48 by the face's own height; on the I-005 build (MapNG patch 0006): 2, both on service roads off the graph, both measuring artefacts (I-005, 15 November 2026: a 0.15 m curb at (635, 172) measured over the service road's centreline 0.12 m below the ground at the curb; a footway edge at (-277, 821) whose top was taken 1 m past a dead end). With the ground and reach rule: T-413 build 25 (HR12 still six at 0.37 to 0.40 m), I-005 and I-007 builds 0 |
| `road-no-speed-limit`, `road-speed-not-mph-step` | Every road edge has a limit in mph (T-408) | every DecalRoad in the navigation graph (`drivability` above 0) must carry `speedLimit`; without it the check is `high`. A value that is not a multiple of 5 mph up to 70 is `low`. `pipeline/speed_limits.py` is what gives MapNG a number for every road way (`docs/speed_limits.md`) |
| `signal-never-changes`, `signal-not-uk-order`, `signal-short-phase`, `signal-missing`, `signals-file-missing` | The level's `signals.json` as the game will run it (T-407, `docs/left_hand_traffic.md`) | a head with no sequence stays red for ever in the game (MapNG gives a sequence only to clusters with two axes), `high`; a controller whose states are not red, red and amber, green, amber, `high`; a phase shorter than its controller's cycle; an OSM signal node with no head within 30 m (MapNG drops a head with no clear spot). Logic in `pipeline/signals_fix.py` (`analyse`), which also repairs the first |
| `road-width-off-dfi` | Drawn carriageway width against the DfI figure (T-406, G0: within 0.75 m where DfI data exists) | `qa/static_checks/widths.py`. The OSM way is sampled every 6 m, 8 m clear of each segment's ends (junction mouths, flares, tapers); at each sample the nearest visible body road (`_b`) that runs along the way within 3 m gives its node width, the whole carriageway, which is what DfI measures (the `_ai` twin is the driving width and is not compared). The median over the way is compared with `width_m` of `widths_full.json` (`--dfi` names another file). Ways with fewer than 3 samples (short, or not drawn) are counted as not compared. `medium` when the DfI match is high or medium confidence, `low` for a low one. Info in `findings.json`: `info.widths` (ways, compared, within, km, by tier). Baseline i007 build: 8 of 158 within; T-406 build: 141 of 158 (5 high or medium misses, all roads MapNG merged, `docs/dfi_widths.md`) |
| `roundabout-osm-anticlockwise`, `roundabout-not-drawn`, `roundabout-two-way`, `roundabout-wrong-way` | OSM roundabouts as drawn, for left-hand traffic (T-407) | the ring's node order must run clockwise; at least 60 % of the ring must have a drivable road within 4 m; the road there must be `oneWay` and run along the ring |
| `junction-line-*`, `junction-mouth-unmarked`, `roundabout-entry-unmarked`, `signal-line-*`, `signal-head-*`, `kerb-radius-*` (`--only junctions`) | Give Way, Stop and roundabout lines at their mouths, signal Stop lines and heads, kerb radii at junction corners (T-404) | `qa/static_checks/junctions.py`: the `jm_*` DecalRoads against the drawn road bodies, which arm gives way decided again from OSM, radii fitted to MapNG's corner paving bands. Definition, tolerances and their sources: `docs/junctions.md` |
| `lane-line-missing`, `lane-line-short`, `lane-line-long`, `lane-line-untagged`, `lane-line-wrong-side`, `lane-line-material` (`--only lanemarks`) | Bus lane, cycle lane and kerbside yellow lines against the OSM tags that ask for them (T-410) | `qa/static_checks/lane_markings.py`: per tagged feature, kind and side, the tagged length against the length the decals cover along the OSM line, with a tolerance for the export's junction trim and cuts. Rules, tolerance and why: `docs/bus_cycle_kerbside.md` |
| `yellow-box-missing`, `yellow-box-border-short`, `yellow-box-border-off`, `yellow-box-hatch-gap`, `yellow-box-hatch-spacing`, `yellow-box-hatch-angle`, `yellow-box-hatch-outside`, `yellow-box-material`, `yellow-box-untagged` (`--only lanemarks`) | Yellow box junction paint (diagram 1043) against the OSM boxes that ask for it (I-009) | `qa/static_checks/yellow_boxes.py`: per mapped box (`road_marking=box_junction`, or `restriction` + `crosshatch` with `reason=junction` or `colour=yellow`) the border must follow the outline within 0.35 m (inset 0.1 m, mitre at most 0.3 m, rounding), the diagonals must be clipped to it, cross at 90 degrees, total 2 x area / spacing within 10 % (2.0 m, or 2.5 m from a shortest side of 9 m), and no inside point may be more than spacing / 2 + 0.3 m from paint; paint with no mapped box is `yellow-box-untagged`. Rules, tolerances and why: `docs/yellow_boxes.md` |

Lanes: the drawn invisible `_ai` DecalRoad of each carriageway, at its drawn width (half width per side), plus any body road with no twin, less 2 m. Service roads, driveways and parking aisles (not in the navigation graph) are reported one severity lower. Roads that may pass a building (driveway, parking aisle, tunnel, covered, bridge, other layer) are not counted for the building check, as in MapNG's `roadCountsAgainstBuildings`.

World coordinates: MapNG maps latitude and longitude linearly over the bounds in `mapng.json`; the checks use the same mapping, so OSM lines up with the DecalRoads to centimetres.

## Game file index

`qa/static_checks/game_index.py` lists the files and material names of the game's `content` zips into `H:\BelfastData\qa\static\game_index.txt` (about 4.5 MB, paths only, not in git, rebuilt when the game's content changes; 0.4 s). The format is the one MapNG's `gameIndex.mjs` reads.

## On the Slice (2026-11-13 run, `belfast_slice.zip`, 3 s of node plus about 25 s of Python)

| Finding | Count | Notes |
|---|---|---|
| MapNG linter | 0 errors, 5 warnings | the two known `Colmesh` warnings, and three textures the game's own materials reference and the game lacks. Stock paths are now checked (T-103 ran `--no-game`) |
| `missing-stock-asset` | 8 | 3 `low` (also dangling in the game); 5 `high`: four `art/sky_gradients/default/gradient_*.png` and `art/skies/clouds/clouds_normal_displacement.png`, referenced from the `sky_and_sun` objects and not shipped by the game. T-104 loaded the level, so these are likely engine defaults, but nothing has shown it |
| `building-in-lane` | 8 | 1 on a driving road: OSM 1260690275 at (-209.5, -81.9), 11.8 m2, 1.68 m deep (gap 1, the known site). The other 7 are on service roads and driveways |
| `terrain-step` | 431 over 15 cm, about 200 of them 25 cm or more | includes the known site: 29 cm at (199, 285) on `dr_Hospital_Road_25_s1_ai` (gap 2). Belvoir Road has steps over 1.1 m at about (256, 702) and (262, 716) |
| `road-missing` | 2 | two service ways at (611, 824) and (611, 780) |
| `road-disconnected` | 4 | islands of 86 to 344 m at the map edge (Mill Road West, Ballylesson Road, Castledillon Road, Woodland Manor) |
| `oneway-missing` | 1 | Hospital Road way 1410878962 at (169, 283), 1 of 2 samples |
| `road-height` | 8 | service roads and driveways, 0.50 to 0.85 m; none on the navigation graph |
| `over-budget` | 0 | 7571 objects, 4052 DecalRoads, 3185 statics, 71.6 MB |

## Limits

- The building check reads the collision mesh of the tiles. Two tiles (`bld_y1_-2`, `bld_y-2_3`) have no Colmesh and are not checked; MapNG's linter warns about them too.
- The terrain step check uses the exported heightfield, not the road surface the car drives on (decals follow the terrain; sidewalk meshes are not included).
- Lane width is the drawn `_ai` width. If T-406 changes road widths the lanes follow, which is what is wanted.
- `road-disconnected` compares with OSM, not with the game: a gap the game closes by itself (it merges nodes within a radius we do not know) would be reported. At 3 m the Slice has about the same number of islands as the game graph from T-302 (21 against 20), and a dump of that graph is the better check once a build has run in game.
- One finding per kind and place is not enforced here: `qa/digest.py` merges findings of one kind within 20 m. `terrain-step` can produce many cards on a rough map (cap 150 per kind in the file).

## Road widths on the T-406 build (15 November 2026)

`--only widths`, DfI file `widths_full.json`, OSM `areas/t406_slice/osm.json`. DfI matched ways in the level: 196 (28.2 km);
158 have 3 or more samples (27.1 km).

| | i007 build | T-406 build |
|---|---|---|
| Ways within 0.75 m of DfI | 8 of 158 (0.56 of 27.1 km) | 141 of 158 (25.6 of 27.1 km, 94 %) |
| high confidence DfI | 3 of 77 | 72 of 77 |
| medium confidence DfI | 3 of 57 | 57 of 57 |
| low confidence DfI | 2 of 24 | 12 of 24 |

All checks, T-407 build against T-406 build (same OSM ways, pinned extract): `terrain-step` 98 against 91 (on navigation
roads 25 against 26, of which 25 cm and over 16 against 6); `kerb-height` 0 and 0; `road-disconnected` 5 and 4;
`road-missing` 7 and 3; `road-height` 9 and 4; `building-in-lane` 2 and 3 (new: OSM building 1258842670 at
(-651.9, 812.4), 11.5 m2, up to 2.4 m into Moyle Walk, drawn 12.5 m wide as DfI says; `docs/dfi_widths.md`); lint and
stock assets unchanged. Nothing was loaded in the game.

