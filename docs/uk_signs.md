# UK road signs (T-409)

A level whose road rules are the United Kingdom's gets UK sign faces, sizes and positions instead of MapNG's Italian (or km/h) ones. The faces are the Department for Transport's own pictures; the shapes and materials are ours. A kind with no correct UK face is not placed.

## Sources

| What | Source |
|---|---|
| Faces | DfT, "Road traffic sign images for reproduction", https://www.gov.uk/guidance/traffic-sign-images (four archives from `assets.publishing.service.gov.uk`, hashes in `rules/uk_signs.yaml`) |
| Terms | Crown copyright; reproduction free of charge without permission, accurately and not in a misleading context, with a Crown copyright statement. Credit line in `CREDITS.md` and the generated level credits (`pipeline/credits.py`, from `data/sources/dft_traffic_signs.json`) |
| Diagram numbers | TSRGD 2016 (SI 2016/362); the Northern Ireland 1997 regulations (SR 1997/386) may number some signs differently. `diagram_ni` is `unverified` for every face: the NI regulations were not read in this task, so any NI-only difference in a sign's number or design is not recorded; the faces are the GB diagrams (TSM chapters 3 and 4 are joint DfT and Department for Infrastructure documents) |
| Sizes | Traffic Signs Manual chapter 3 (Tables 2-2, 3-1, 8-1, 8-2, Appendix A) and chapter 4 (Appendix A Table A-1), by the speed limit of the road served |
| Mounting | TSM 3 section 1.9.1 and 8.17.4: lower edge 2.3 m (roads of 40 mph or under, footways) or 1.5 m; 76 mm post |

`rules/uk_signs.yaml` has every face with its diagram, the picture it comes from (archive and file name), the shape the plate is cut to, and its sources. `tests/rules/test_uk_signs.py` checks the YAML against the table in the MapNG patch.

## What is placed

| Placed kind | UK face | Notes |
|---|---|---|
| give_way | 602 | A Give Way for every minor arm of a junction, mapped or implied (`impliedGiveWays`), not just the mapped ones |
| no_entry | 616 | |
| one_way | 652 | |
| roundabout | 510 (warning triangle) | UK roundabouts have no "roundabout" regulatory sign at the give way line; the advance warning stands 45 to 245 m back by speed (TSM 4 Table A-1), skipped when under 3 m from the Give Way |
| speed | 20 30 40 50 60 mph roundels | Only a **mapped** `maxspeed`: a way whose `belfast:speed_source` is `default` or `inherited` gets no sign |
| bump | 557.1 triangle over its 557.2 plate | |
| curveLeft / curveRight | 512 | advance by speed |
| reverseLeft / reverseRight, windingLeft / windingRight | 513 | |
| stop | 601.1 | Face, shape and size built and unit-tested; the Slice has no mapped stop, so no instance exists in the level |

Dropped, never placed in a UK level (`dropped:` in the YAML): `priority_road` (not a UK sign), `chevronLeft` and `chevronRight` (diagram 515 is not among the DfT's published pictures: 71 on the Slice), speed limits above 60 mph (70 mph is the national speed limit sign, diagram 671).

Siting: on the nearside (left), facing the traffic; the sideways offset and the distance from a junction are MapNG's (`services/roadSigns.js`). A warning sign for a hump is placed 30 m back only where the road runs straight back to it (else 20 m, else 12 m, else left out): a sign put straight back round a bend would stand in a field facing nobody.

## How it is built

```text
uv run --no-project --python 3.12 --with pillow --with numpy --with pyyaml python pipeline/uk_signs.py fetch     # once: 4 archives into H:\BelfastData\signs\dl, sha256 checked, gov.uk hosts only
uv run --no-project --python 3.12 --with pillow --with numpy --with pyyaml python pipeline/uk_signs.py build --out DIR --level belfast_slice
```

`tools/mapng_export.py export` runs `build` (no network at export time; the archives must be fetched) and adds `levels/<level>/art/uk_signs_cubewood/` to the zip: one plate shape per face cut to the sign's outline (face toward local -Y, lower edge at z 0, 1 m along the measure the manual sizes it by, scaled in the level), one shared post shape, `main.materials.json`, and the textures (`uk_sign_<face>_cubewood.color.png`, power of two). The pictures are cropped to their non-white box, checked against the design aspect (4 %), and resized. No picture is committed (`.gitignore`, T-414).

MapNG patch 0018 places a plate and a post per sign (`sign_<kind>_<n>`, `sign_post_<n>`).

## Checks

- `qa/static_checks` kind `signs` (`signs.py`, tests `tests/static_checks/test_signs.py`): every plate's face normal points against the travel direction of the road it serves (30 degrees), stands on the nearside, a one-way sign serves the permitted direction (a No Entry the opposite), and every plate shape's front has normal -Y and winds that way. Findings `sign-no-road`, `sign-wrong-side`, `sign-wrong-direction`, `sign-wrong-facing`, `sign-shape-orientation`.
- `qa/sign_frames.py` (`plan`, `install`, `capture`, `judge`, `restore`; test `tests/qa/test_sign_frames.py`): frames from the Covet's driver camera 20 m before up to two signs of each face, then the local model is asked which signs it sees.

### Result on the Slice (`H:\BelfastData\mapng\t409\belfast_slice.zip`, area `t413_slice`)

Static check, 272 plates, all pass: bump 22, curveLeft 5, curveRight 4, give_way 166, no_entry 10, one_way 29, reverseLeft 3, roundabout 4, speed 29. Facing error: mean 1.5 degrees, largest 23.5 (limit 30). 12 plate shapes checked, none wrong. (A first run found 9 hump signs with no road to face and one on the wrong side: the sign put 30 m back round a bend; fixed in the patch, above. One No Entry was matched to the wrong road by the check; fixed in the check.)

Game, QA profile only (`gamectl start`, `load-level belfast_slice`, 22 frames at 1280 x 720, driver camera `occupant.FR`, 55 degrees, eye height 1.06 m, noon): console 0 errors, 19 warnings none from our files (all `extension is quite slow`, `getUIAppsData`, achievements, plus one unattributable `GFXd3d12StreamingTextureManager ... dds load keeps failing for texture , pinning it at mip 3` with an empty texture name; a shorter baseline run of the original zip did not log it). Frames, manifest and results: `H:\BelfastData\signs\frames\2026-12-13_190750\`. Model: Qwen via `tools/vlm.py`, game closed.

| Face | Whole frame | 8x crop round the sign |
|---|---|---|
| bend_left_512 | 2/2 | 2/2 |
| bend_right_512 | 2/2 | 2/2 |
| double_bend_left_513 | 2/2 | 2/2 |
| give_way_602 | 2/2 | 2/2 |
| no_entry_616 | 2/2 | 2/2 |
| one_way_652 | 2/2 | 2/2 |
| road_humps_557_1 | 1/2 | 2/2 |
| roundabout_510 | 0/2 | 2/2 |
| speed_30, 40, 50 | 2/2 each | 2/2 each |
| stop_601_1, speed_20, 60, double_bend_right_513 | none on the Slice | |
| total | 19/22 | 22/22 |

The first whole-frame run scored 17/22; its prompt called the one-way sign one with "the words one way", which diagram 652 does not have (a white arrow on blue). The prompt was corrected and all frames rejudged (results of the first prompt are kept as `sign_results_prompt1.json`). The three whole-frame misses were looked at: the faces are right (roundabout 510 and the humps triangle are drawn correctly) but a 0.6 m sign at 20 m is 22 to 30 pixels wide at 1280 x 720, too small for the model to resolve a roundabout ring or a hump profile. Enlarged 8x, all 22 are read. The sizes are the manual's, not tuned to the frame.

One capture (`speed_30__sign_speed_176`) is flagged by the sweep's own placement check (car tilted 9.8 degrees on the verge, heading 10.7 degrees off the road); the sign was still read.

## Not done

- NI 1997 diagram numbers: unverified, kept as such.
- Stop signs: none are mapped on the Slice, so there is no frame for 601.1.
- Chevron boards: no face (above). Left out until a source is found.
- Give Way size: TSM 3 Table 3-1 does not say whether its size is the width or the side of the triangle; taken as the width (equilateral, so the same).
- Readability at 20 m in a headset: not measured; only the monitor-resolution frames above.
