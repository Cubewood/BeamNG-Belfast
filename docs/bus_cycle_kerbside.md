# Bus lanes, cycle lanes and kerbside lines from OSM tags (T-410)

MapNG patch 0019 (`services/ukLaneMarkings.js`, hooked into `getLayeredRoadDecals`) draws these lines on UK levels from the tags of a way. The rules are in `rules/uk_markings.yaml` (`bus_lane_1049a`, `cycle_lane_1049b`, `cycle_lane_advisory_1004`, `yellow_single_1017`, `yellow_double_1018_1`). No new material: every line uses an existing `uk_*_cubewood` material, so the level's materials file does not change and no extra game load check is needed for this task.

## Tags read

`left` and `right` are relative to the way's direction (node order). Positive offsets in MapNG are the way's left, the kerb side of a forward lane in left-hand traffic; the static check measures the side again from geometry.

| Line | Tags (the most specific of `<key>:left` or `:right`, then `:both`, then the plain key) | Notes |
|---|---|---|
| Bus lane | `busway[:side]` = `lane` or `opposite_lane` | contraflow lanes are drawn on the side tagged |
| | `busway[:side]:conditional` = `lane @ (...)` | a timed lane has the same line (TSM 3 9.3 gives one boundary line; times are on upright signs) |
| | `cycleway[:side]` = `share_busway` | cyclists use a bus lane, so there is one |
| | `bus:lanes`, `bus:lanes:forward`, `bus:lanes:backward` (and `:conditional`) | lane values left to right in the direction of travel; `designated` is a bus lane. Only a kerbside lane gets a boundary line (below) |
| Cycle lane | `cycleway[:side]` = `lane` or `opposite_lane` | `cycleway[:side]:lane` = `exclusive`: mandatory (1049B, continuous 150 mm). `advisory`, `pictogram` or absent: advisory (1004 or 1004.1 at 100 mm). Not drawn on a side that has a bus lane |
| Single yellow | `parking:<side>:restriction:conditional` (or `parking:condition:<side>:conditional`) = `no_stopping`, `no_parking` or `no_standing @ (...)`, with no unconditional restriction | waiting prohibited for part of the day (1017) |
| Double yellow | `parking:<side>:restriction` (or the older `parking:condition:<side>`) = `no_stopping`, `no_parking` or `no_standing` | at all times (1018.1). A conditional on top of an unconditional base is still at all times |

`parking:<side>=no` is not read: it says there is no parking lane, not that waiting is prohibited.

`bus:lanes` lists. A one-lane list is the whole carriageway half: no boundary line. In `bus:lanes:forward` the first lane is the way's left kerb lane; in `bus:lanes:backward` the first lane is the way's right kerb lane (its own left). In `bus:lanes` with no direction, or in a one-way way's list, the list covers the whole carriageway, so both the first and the last lane are kerbside. A `designated` lane that is not kerbside (`yes|designated|yes`, `yes|designated` in a two-way direction) is not placed.

Not read: `lanes:bus`, `lanes:psv*` (lane counts, not positions), `bus=*`/`psv=*` on the way, `cycleway=opposite*` without a side, `cycleway:*=track` and `separate` (not a painted lane). Ways that are not public roads (`service`, `track`, paths) get nothing.

## What is drawn

| Kind | Material (`textureLength` m) | Paint | DecalRoad width | Position |
|---|---|---|---|---|
| Bus lane line 1049A (NI 1049) | `uk_solid_white_cubewood` (2) | 250 mm, 300 mm from 40 mph (yaml `width_by_speed`) | 0.3333, 0.4 | 3.0 m in from the lane edge line, never closer than 0.6 m to the centre line, never leaving the other direction less than 2.5 m where the carriageway has the room (at least 1.0 m) |
| Mandatory cycle lane 1049B | `uk_solid_white_cubewood` (2) | 150 mm (TSM 3 11.3.1, 11.5.1; 200 and 250 mm are for lanes 2 m or wider) | 0.2 | 1.5 m in from the lane edge line, same limits |
| Advisory cycle lane | `uk_warning_1004_cubewood` (6), `_1004_1_` (9) over 40 mph | 100 mm (TSM 3 11.4.1) | 0.1333 | 1.5 m in |
| Single yellow 1017 | `uk_solid_yellow_cubewood` (2) | 75 mm, 100 mm over 40 mph (yaml) | 0.1, 0.1333 | outer edge 250 mm from the kerb (`styleHalfWidth`, the asphalt's half width) |
| Double yellow 1018.1 | `uk_double_yellow_1018_1_cubewood` (2) | two lines and a gap, 3 x 75 mm (3 x 100 mm over 40 mph) | 0.3, 0.4 | outer edge 250 mm from the kerb |

Speed comes from `maxspeed` (`ukSpeedMph`, 30 mph when unmapped). The layers are named `line_uk_<kind>_<side>`, so MapNG's junction trim (4 m at a junction side, as for the edge lines) and the paint cut at crossing roads (2 m margin) apply to them. Each DecalRoad is named `uk_<bus|cym|cya|ys|yd>_<l|r>_w<feature id>_<n>` (`uk_bus_l_w18582101_seg_0_3`, n counts the line's pieces over the whole level, so it is unique across road folders; a cut piece adds `_<k>`), which is how the check finds a line's way and side. The usual `dr_<road name>_s<n>_<layer>` name is not used: the export cuts names at 48 letters, and a long road name would lose the code (the first version of this patch did, and the check reported 6 of 7 ways as missing). A UK way that asks for these lines is not merged with its neighbours (`getDecalMergeStyleKey` plus the specs and the segment id in the UK merge key): a merge may turn a way round, and its left and right would swap. Other countries are unchanged.

**Choices without a source:** the bus lane's 3.0 m (TSM 3 gives 3 m as the least recommended and 4.25 m wanted, but the carriageway here is the DfI width and rarely 4.25 m wider than the other lane), the cycle lane's 1.5 m, 250 mm for a bus lane up to 40 mph (the yaml's width by speed; NI's default), advisory as the default cycle lane, and the yellow line's position from the kerb (TSM 3 13.4 gives 250 mm for diagram 1017 and 1018.1, taken here to the outer edge of the paint).

Not drawn (legends need textures; they are a follow-up): the BUS LANE legend (1048), the cycle symbol (1057), the lane's start taper (1010) and the change to a broken line at side roads, bus-stop interruptions, the yellow lines' transverse end marks, kerb blips.

## Yellow boxes: not implemented

OSM has an established tag for a box junction: `road_marking=restriction` with `pattern=crosshatch`, `reason=junction`, `colour=yellow` (OSM wiki, Key:road_marking; its example photograph is a Belfast box junction). MapNG's Overpass filter does not fetch `road_marking`, so none of the pinned cuts (`slice`, `city_south`, `full`) can say whether Belfast has any mapped. No box was placed and no box is invented here. To do it: widen the extract to `road_marking=*` (a task of its own, one Overpass query per area), and place boxes from mapped features only; a box without one needs an entry in `data/overrides/` naming its evidence (never Google Maps content). The materials `uk_box_hatch_1043_cubewood` and `uk_box_hatch_1043_wide_cubewood` and the rule `yellow_box_1043` exist already.

## Evidence for the tags

Counts from the pinned cuts in `H:\BelfastData\osm\cuts` (way tags):

| Tag | slice | city_south | full |
|---|---|---|---|
| `busway:left`/`:right`/`:both`/`busway` = lane | 0 | 5 | about 240 (including `:conditional`) |
| `bus:lanes[:forward\|:backward]` | 0 | 3 | about 85 |
| `cycleway[:side]` = share_busway | 0 | 8 | about 300 |
| `cycleway[:side]` = lane | 0 | 0 | about 270 |
| `parking:*:restriction`, `parking:condition:*` | 0 | 0 | 0 |

The kerbside yellow lines are therefore tested by fixtures only: no way in any cut carries a parking restriction tag.

## The check (`--only lanemarks`)

`qa/static_checks/lane_markings.py` (its docstring has the full rules). For each tagged feature, kind and side:

- **Tagged length**: the OSM line inside the map, less MapNG's road margin (0.015 of the map's width, about 31 m on 2048 m).
- **Placed length**: the stretch of the OSM line the decals run along. Decal nodes are projected onto the line and the steps added, so an offset curve's own length on a bend does not count.
- **Tolerance**: the line may be shorter than the tag by what the export trims, and never longer than the tag plus 1 m. Where another way W meets the line (a shared OSM vertex), the paint cut removes W's carriageway plus 2 m each side, and the lines run about 3 m off the centre line, where the mouth's kerb return has flared (6 m radius on residential streets), so 3 m more each side; the junction trim is 4 m at a way end. At a way end the allowance is max(4 m, half W's width + 5 m), at an inner vertex W's width + 10 m, plus 1 m. W's width is its `width` tag (DfI) or 14 m untagged (4 m for footways and paths, which cut a line too). Measured on city_south: cuts at 6 to 6.6 m side roads are 14.8 to 15.3 m long, the model gives 16.0 to 16.6 m. A tag needs a line only when more than 3 m (the cut's shortest piece) can be left: an 8 m way between two junctions may lose its line entirely (`fully_trimmable`).
- **Gaps one by one**: the length tolerance is a total, so every stretch with no line must also lie within reach of a junction. One that no junction explains is `lane-line-gap`.
- Also: a tag with no decal (`lane-line-missing`), a decal with no tag (`lane-line-untagged`), a decal on the wrong side of the way by its median offset measured from the geometry, left positive (`lane-line-wrong-side`), and a wrong material (`lane-line-material`). All are `high`.

The tags are read with MapNG's own reader (`lane_specs_runner.mjs`), so the check and the export interpret them alike; what the check does not repeat is the placement.

## Results

**Slice** (`H:\BelfastData\mapng\t410\belfast_slice.zip`, patches 0001 to 0019): 0 tagged, 0 placed. Against the T-409 build (`t409\belfast_slice.zip`): the same 2160 entries; 1119 byte-identical, 911 `items.level.json` files equal once the random `persistentId` is dropped, 122 `.dae` equal but for their created and modified stamps, and `sky_and_sun`, the cubemap and terrain materials, forest brush files, `info.json` and `mapng.json` differ only in GUIDs and timestamps; `export_report.txt` differs in times. Every DecalRoad is identical. Static checks (all kinds): 321 findings, 53 high, on both builds; no kind has a different count and no single finding differs.

**city_south cut**: a full MapNG export of the cut (area `t410_city`, centre 54.5545 N, -5.908 E, 2048 m, `t30` heights, 15 s of export; `H:\BelfastData\mapng\t410\city\belfast_city_south.zip`). Seven features ask for a line, all bus lanes on Saintfield Road:

| Feature | Side | Tagged m | Placed m | Allowance m | Pieces |
|---|---|---|---|---|---|
| 26279075_seg_0 (`bus:lanes` designated first, one-way) | left | 48.6 | 35.5 | 35.2 | 2 |
| 121286140_seg_0 (`bus:lanes:backward`) | right | 140.6 | 95.8 | 98.2 | 4 |
| 403896911_seg_0 (`busway:right`) | right | 662.3 | 567.5 | 148.2 | 9 |
| 626279863_seg_0 (`busway:right`) | right | 317.9 | 263.4 | 101.8 | 5 |
| 1086033339_seg_0 (`busway:right`) | right | 62.3 | 62.3 | 21.3 | 1 |
| 1412498892_seg_0 (`busway:left`) | left | 8.2 | 0 | 21.0 | trimmed away |
| 1412498894_seg_0 (`busway:left`) | left | 13.6 | 5.4 | 21.4 | 1 |

The check reports 0 findings (7 tagged sides, 1253.3 m; 6 placed, 1030 m; one trimmed away). The checks earlier in this task found two faults, both mine and both in the patch or the check, not the data: the first version named a line after its road, and the export cut long road names at 48 letters, so 6 of 7 ways read as "missing"; and the first tolerance ignored the footways that cut a line (gaps of 1.9 and 4.5 m beside a footway at the way's 12.9 m and 311.8 m).

## Not verified

No game run. In the game, look at: the lines' dash and texture phase, z-fighting with the edge, centre and warning lines (a bus lane line 3 m in from the edge line, a yellow line 250 mm from the kerb), that a yellow line sits between the kerb and the kerbs' blend, and whether a line cut at a mouth ends cleanly. The kerbside yellow and the cycle lines have no real tag in any cut: they are tested on fixtures only.
