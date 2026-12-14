# Yellow box junctions from OSM (I-009)

MapNG patch 0020 (`services/ukYellowBoxes.js`, hooked into `generateJunctionMarkingDecals`) paints diagram 1043 (NI 1043) inside every yellow box that OSM maps, on UK levels only. Rule: `yellow_box_1043` in `rules/uk_markings.yaml` (border 200 mm, diagonals 150 mm, 2.0 m apart when the shortest side is under 9 m and 2.5 m from 9 m, crossing at 90 degrees, TSM 5 8.1, SR 1997/386 Schedule 6 diagrams 1043 and 1044). No box is invented: a box without a mapped way gets no paint (a box with no OSM evidence would need an entry in `data/overrides/` naming its evidence).

## What is fetched

`road_marking` is now a way key in MapNG's `OSM_FILTER` (`services/overpassQuery.js`, query version 4) and in the copy in `pipeline/osm_pin.py` (the equality test in `tests/pipeline/test_osm_pin.py` compares them). The pinned cuts were recut: `docs/osm_pin.md`, "Road markings (I-009)". The extract has 39 ways with a `road_marking` key and no nodes; one is in Belfast (box 54.52 to 54.63 N, -6.03 to -5.86 E).

## Which ways are boxes

`isYellowBoxWay(tags, nodes)`: a closed way (4 or more nodes, first = last), with no `highway` tag, and

| Tags | Box? |
|---|---|
| `road_marking=box_junction` | yes (the older tag; the Belfast way has it) |
| `road_marking=restriction` + `pattern=crosshatch` + `reason=junction` (with or without `colour=yellow`) | yes |
| `road_marking=restriction` + `pattern=crosshatch` + `colour=yellow`, no `reason` | yes |
| `restriction` + `crosshatch` with a `reason` other than `junction` (for example `bus_stop`) | no: a yellow hatched area, not diagram 1043 |
| `restriction` + `crosshatch`, no `reason` and no `colour` | no: a hatched area (diagram 1040 is white) |
| `restriction` + `stripes` | no |
| `road_marking=yes` or `no` (on a highway way) | no: says whether the road is marked, not a box |
| an open way, or a way with a `highway` tag | no (a road with a marking tag is a road) |

Counts in the pinned extract (whole file): 19 `restriction`+`crosshatch`+`reason=junction`+`colour=yellow`, 9 `restriction`+`crosshatch` with neither, 6 `restriction`+`stripes`, 3 `yes` on highway ways, 1 `no`, 1 `box_junction`: all in the Republic but the last, which is Belfast's.

`parseOverpassResponse` keeps a way that passes the test as a feature of type `road_marking` (clipped to the map like any polygon) and drops every other `road_marking` way as it always did. A way that also carries a building, landuse or other area tag stays what that tag makes it; a way with `highway` stays a road. Nothing else reads the type: a build with and without the box differs only in the box's own DecalRoads (checked below).

## What is drawn

For each box (UK road rules only, all corners inside the map's road margin of 0.015 of its width, at least 4 m2, outline not crossing itself), in the level's `junction_markings` folder, material `uk_solid_yellow_cubewood` (`textureLength` 2):

| Part | Name | Width | Where |
|---|---|---|---|
| Border | `uk_box_b_w<way id>_<n>` | 0.2667 (200 mm of paint in the 75 % texture) | one DecalRoad per outline edge, along a line half a border width (0.1 m) inside the outline, so the paint's outer edge is the mapped outline. Corners are mitred; a sharp corner's vertex is held within 0.3 m of the outline vertex |
| Hatch | `uk_box_h_w<way id>_<n>` | 0.2 (150 mm) | straight diagonals in two families at 90 degrees to each other, each 45 degrees off the box's long axis (the long axis of its smallest-area bounding rectangle); a line of each family runs through the rectangle's centre; parallel lines are 2.0 m apart (2.5 m from a shortest side of 9 m), perpendicular distance; each is clipped to the border's centre line, so it ends under the border; a scrap shorter than 0.25 m is dropped |

A node every 4 m at most; node heights are the terrain's plus 0.1 m, as for the stop lines next to it. Border pieces have `renderPriority` 1 and the hatch 2; `breakAngle` 1. Names count per way (`n` from 1), so they are unique across the level; the way id is in the name for the static check.

**Why lines and not `box_hatch_1043`:** `uk_box_hatch_1043_cubewood` (and the `_wide_` one) is a square tile that repeats along a DecalRoad strip 2.83 m (3.54 m) wide, with the diagonals fixed at 45 degrees to the strip. A strip is a straight band with square ends: laid over a box it cannot be clipped to a quadrilateral, so it would paint over the road beyond the outline and leave the slanted sides jagged. Diagonals as 150 mm lines clipped exactly to the outline have no such overspill, and they follow the spacing rule and the 90 degree aim directly. No new material is needed, so the level's materials file is unchanged and no extra game load check is needed for this task. The two box materials stay in the level, unused for now.

**Choices without a source:** the border's centre line 0.1 m inside the outline (the diagram gives a 200 mm border; whether the mapped outline is its outer or centre line is not stated, and the outer edge puts no paint outside what was mapped); the hatch's phase (a line of each family through the box's centre, so the pattern is symmetric); the hatch's reference direction (the long axis of the minimum-area rectangle; the diagram allows 60 to 120 degrees between the families and any size or shape); the 4 m2 minimum (the GB size is 3 m by 2 m or more); a corner notch of about 0.1 m at the outer corner of a border where two strips meet (each strip stops at the inset vertex). Not drawn: the half form (diagram 1044, which NI prints beside 1043); where a box may be (junctions, signal roundabouts, road narrowings) is not judged, a mapped way is taken as evidence.

## The check (`--only lanemarks`)

`qa/static_checks/yellow_boxes.py` (its docstring has the full rules), run from the `lanemarks` step after the lane lines. The mapped boxes are read by MapNG's own reader (`box_specs_runner.mjs`, which calls `isYellowBoxWay`); the paint is measured from the DecalRoads and the OSM outline, not from MapNG's plan.

| Finding (all `high`) | Meaning |
|---|---|
| `yellow-box-missing` | an expected box has no paint at all |
| `yellow-box-border-short` | more than 0.5 m of the outline has no border centre line within 0.35 m |
| `yellow-box-border-off` | a border node is more than 0.35 m from the outline, or outside it by more than 5 cm |
| `yellow-box-hatch-gap` | no diagonals, or a point of a 0.25 m grid inside the box (clear of the border) is more than spacing / 2 + 0.3 m from any paint |
| `yellow-box-hatch-spacing` | the diagonals' total length is not within 10 % of 2 x (area inside the border's centre line) / spacing, for 2.0 m or 2.5 m by the shortest side |
| `yellow-box-hatch-angle` | a diagonal is not at 90 degrees (within 3) to the others |
| `yellow-box-hatch-outside` | a diagonal node is more than 0.15 m outside the outline: it was not clipped |
| `yellow-box-material` | a piece does not use `uk_solid_yellow_cubewood` |
| `yellow-box-untagged` | paint for a way that is not an expected box |

Tolerances: the border's offset is 0.1 m, a mitre on a sharp corner is held to 0.3 m, node coordinates are rounded to 1 mm: 0.35 m allows all of that and a 5 cm slop, and is far below a wrong side (a missing edge is metres bare). The hatch distance is the geometry's: two crossing families `s` apart leave no point farther than `s / 2` from a line; 0.3 m allows for the grid and the dropped scraps in the corners. The `duplicate-object-name` check (T-410) counts the box DecalRoads too.

## Result

Test build `H:\BelfastData\mapng\i009\belfast_i009_box.zip`: area `i009_box`, centre 54.6004 N, -5.9357 E, 2048 m, `t30` heights, `--pinned-osm full`, patches 0001 to 0020, 34 s of export. The one box, way 623116761 (note on the way: "Couldn't find a proper tag as this is arguably not map-worthy, but having this way in the db makes imagery alignment much easyer"): shortest side 11.3 m, longest 13.2 m, area 123.8 m2, spacing 2.5 m.

| Measured | Value |
|---|---|
| Outline | 45.09 m |
| Border | 4 pieces, 44.27 m of centre line (the inset ring is shorter than the outline), 0 m of outline bare, farthest node 0.100 m from the outline |
| Hatch | 13 diagonals, 95.9 m (95.5 m expected), no clipping needed beyond the plan's (0.000 m outside the outline), farthest point from paint 1.23 m (limit 1.25 + 0.3) |
| Findings of the box check | 0; `duplicate-object-name` 0 |

The same area built without the box (the way taken out of `osm.json`, same MapNG): the two zips have 6371 entries each and differ in no file but the `junction_markings` items file, which gains exactly 17 DecalRoads (the 4 + 13 above) and loses none, plus GUIDs, timestamps and the report's counts. So no other part of the level reads a `road_marking` feature.

`--only lanemarks` on that area reports 42 lane-line findings (23 `lane-line-wrong-side`, 16 `lane-line-gap`, 2 `lane-line-short`, 1 `lane-line-missing`) with the box and the same 42 without it: they are bus and cycle lanes in the city centre, T-410's check meeting data it was not tuned on (T-410 validated it on `city_south` only). They are not this task's; see the follow-up in the report.

Slice rebuilt with patches 0001 to 0020 (`H:\BelfastData\mapng\i009\slice\belfast_slice.zip`, area `t413_slice`, `gpxz`): all 4701 DecalRoads are identical to the T-410 build's, and every file is identical but for persistentIds, GUIDs and timestamps; all static checks: 321 findings, 53 high, the same finding for finding.

## Seen in the game (14 December 2026)

The test build `H:\BelfastData\mapng\i009\belfast_i009_box.zip` was loaded in the QA profile (added next to the other mods for the run, then removed) and photographed from the Covet's driver seat on three approaches (Millfield from the north and south at 25 m and 10 m, Francis Street at 20 m and 8 m) and from three raised free-camera views. Frames: `H:\BelfastData\mapng\i009\frames\2026-12-14_193515\`. The box sits on the Millfield / Francis Street signal junction. The border and all 13 diagonals draw as solid yellow lines on the road surface, crossing at 90 degrees and ending at the border; no z-fighting with the white lines was visible. From the driver's seat it is plain at 8 to 10 m and a thin yellow band at 25 m. Console: 0 errors beyond the known baseline, no warning names a `uk_*` material or `junction_markings`. The area brings 153 `WaterBlock` warnings for city-centre fountains (MapNG water, not this patch).

Still not checked: the 0.1 m corner notch (too small to see at 1280x720), paint on a raised junction (this one is flat), and the view in the headset. The only Belfast way is mapped "for imagery alignment"; it is drawn because the tags say it is a box.
