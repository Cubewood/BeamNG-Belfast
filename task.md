# BeamNG Belfast: project plan and task queue

*Last updated 11 November 2026. Planned against BeamNG.drive 0.40.4; the install is now 0.40.5 (found in T-005).*

## 0. Where things stand (read this first in a new session)

**M0 is done except T-011. M1 is done up to the VR drive (11 November 2026).** T-101 to T-104 and T-308 passed and are on `dev` (pushed). Details: `docs/spikes/mapng.md`, `docs/mapng_export.md`, `docs/belfast_slice.md`, `docs/spikes/baseline.md`, `docs/flagspot.md`; M0 details in `docs/spikes/mcp.md`, `docs/spikes/vlm.md`, `docs/spikes/gpu.md`, `docs/gamectl.md`, `docs/loopkit.md`.

**How we work.** On 10 November an orchestrated run of M0 used about 72% of a 5-hour usage limit, so scheduled unattended running is on hold and T-011 is deferred. On 11 November you asked for an orchestrated session again; it ran T-101, T-308, T-102, T-103 and T-104, one agent per task. Default for a new session is still: `Read task.md section 0 and CLAUDE.md, then do T-xxx.` Ask for orchestration when you want it.

**13 to 15 November 2026 (orchestrated session, one agent at a time after the usage limit was hit three times).** Done and on `dev` (pushed): T-106, T-201, T-202, T-203, T-205, T-206, T-207, T-208, T-301, T-303, T-304, T-305, T-306, T-307, T-311, T-401, T-402, T-403, T-408, T-412, T-803, I-002, I-004, I-006. T-804 is blocked (its repository is gone). T-204 stays `todo`: LiDAR covers only 2.9% of the slice. T-105 (VR drive) is deferred by you.

**Where the roads stand.** The drive gate (G3) fails: 8 of 10 routes, two repeatable crashes, both diagnosed in `docs/spikes/drive-crashes.md`. (1) (141, 276) on the Hospital Road slip: a wheel hits a 0.40 m kerb (MapNG's design is 0.15 m) while the AI sits 1.5 to 2 m left of the slip centre after a 3-lane to 1-lane fork. Tasks: I-005 (cap kerb height, MapNG patch 0006), I-007 (AI line through the fork). (2) (-196, -146) at Lady Ishbel Avenue: no part damaged; the GPXZ data drops 3.3 m in 12 m and the car scrapes in the dip. Since 15 November this is logged as `scrape`, not `crash`, and does not fail G3 (tested offline only). Task: I-008 (check the drop against OSNI heights). T-413 is `blocked` but its patch 0005 is kept: the in-lane step at Hospital Road / Newtownbreda Road is gone. The step check now counts only steps wholly inside the lanes: 100 left, 23 on navigation roads, worst 0.61 m on Milltown Road at (-39, 333) (parallel carriageways that share no node). The kerb check (`--only kerbs`) finds 48 kerbs over 0.20 m at a lane edge, 26 on navigation roads. Qwen (`docs/spikes/vlm-eval.md`) is trusted only for terrain-step at 0.7 and missing-texture at 0.8; it flags 77% of clean frames, so G4 blocks on those two types and the rest goes to a review queue. I-003: the UK markings textures are now written at 16x16 in code; not yet confirmed on a level load. The UK markings patch has not been looked at in game.

**Starting a session.** `dev` lives in the worktree `.claude/worktrees/agent-a7f69718cf66e41f5` (branch `loop/T-307`): merge task branches there, run the tests, then `git fetch -q . loop/T-307:dev` and `git push origin dev`. Game and export tasks run in the main checkout (it has the MapNG submodule): `git submodule update --init`, then `python tools/mapng_patches.py apply`. The current build is `H:\BelfastData\mapng\t413\out\belfast_slice.zip` (also in the QA profile); routes in `qa/routes/belfast_slice.json` match its graph. **Ready next:** I-005 (see the line below), I-007, I-008, I-003 (confirm on load), then T-407, T-309, T-406, T-404, T-409, T-410, T-310. Run one agent at a time; QA images go to Qwen.

**Latest result (15 November, 00:27).** The drive gate passes for the first time: 10 of 10 routes, G3 pass, on the I-005 build `H:\BelfastData\mapng\i005\out\belfast_slice.zip` (MapNG patches 0001 to 0006; this zip is now the one in the QA profile, and it supersedes the T-413 build named above). Patch 0006 builds kerbs and walkways at the solved road heights: kerb tops over the road went from 27 findings to 2, none on navigation roads; in-lane steps 96, 23 on navigation roads. Both old crash points now log a `scrape` and the route completes: (141, 276), where the AI still runs its left wheels about 0.9 m off the slip (I-007), and (-197, -146) in the Lady Ishbel dip (I-008). The scrape rule is therefore confirmed in game. I-003 is done: no TextureCooker errors on load. I-005 is `blocked` on its literal Done-when: two kerbs remain on service roads, 0.30 m at (-277, 821) and 0.23 m at (635, 172). The kerb check now measures a face's top over the nearest lane's road height (changed by the I-005 agent; not reviewed line by line). Console: 11 warnings for a missing licence plate template for `belfast_slice`, not yet a task. **Ready next is now:** I-007, I-008, the two service-road kerbs under I-005, then T-407, T-309, T-406, T-404, T-409, T-410, T-310. Debug builds `dbg*` under `H:\BelfastData\mapng\i005` can be deleted.

**15 November, afternoon (orchestrated, one agent at a time; you lifted the 09:00 to 18:00 rule for that day only).** I-005, I-007 and I-008 are done and on `dev` (pushed). The current build is `H:\BelfastData\mapng\i007\out\belfast_slice.zip` (MapNG patches 0001 to 0007, installed in the QA profile); it supersedes the I-005 build. Drive gate: 10 of 10, G3 pass, no console errors, no scrape on the Hospital Road slip (car 0.39 m from the slip centre 10 m past the fork, was 1.79 m). The one event left is the Lady Ishbel `scrape` at (-196, -146): the 3.37 m in 12 m drop is real per OSNI 10 m heights (no second source reaches the site), so nothing was flattened. Kerb check: 0 findings on i007 (still 25 on the T-413 build); the two service-road kerbs were measuring mistakes, and the check now measures a face over the ground beside it on the lane side. Step check: 98, 25 on navigation roads (worst still Milltown Road). `qa/drive_suite.py run` takes `--allow-daytime`; the default still refuses. Not queued, low priority: ease the vertical curve at the Lady Ishbel junction mouth (MapNG); a footway at (-277, 822) sits 0.3 m over its own path, off every lane; the step check measures `_ai` lead-in roads 0.4 m wider than body roads; the licence plate template warnings. T-407 ran the same evening (`docs/left_hand_traffic.md`) and is `blocked` on its literal Done-when: AI kept left, went clockwise round the C302 roundabout and drove no one-way the wrong way; all 28 signal heads follow the UK order; six heads that stayed red for ever are fixed by `pipeline/signals_fix.py` in the export. But one car ran a red 25 m after another light, because the game's AI only looks for the next light 20 m past the last (`ai.lua:4830`); that is a game limit, so you decide whether T-407 counts as done. The build with working lights is `H:\BelfastData\mapng\t407\out\belfast_slice.zip` (10 of 10, G3 pass); the QA profile still holds the i007 zip. Unchecked: the 3 m ring, 5 of 14 signal controllers, give-way and stop signs. T-406 (road widths) also ran and is `blocked`, on branch `loop/T-406`, not merged: the new widths check goes from 8 to 141 of 158 DfI ways within 0.75 m, but the t406 build fails the drive gate (4 of 10; six routes need rebuilding for the changed graph, and the driven ones show new scrapes and wrong-side samples that are not yet explained), and 5 ways need a MapNG patch. Details in the T-406 row and, on that branch, `docs/dfi_widths.md`. Build: `H:\BelfastData\mapng\t406\out\belfast_slice.zip`. A second pass that night fixed three of the causes but the best build (`t406d`) is still 9 of 10; see the T-406 row. **Ready next is now:** T-309, T-404, then T-406 again at opus xhigh (an opus pass got the t406e build to 10 of 10 completed but one bump of 8.3 at the Lady Ishbel drop still fails G3; patches 0008 to 0010 live on `loop/T-406` only; see the row), T-409, T-410, T-310, and the in-lane steps left from T-413 (Milltown Road parallel carriageways).

**18 November 2026 (orchestrated, one agent; you lifted the 09:00 to 18:00 rule for that day only).** T-404 ran at opus xhigh and is `done` and on `dev`. You accepted its one failing item, the 20 short kerb corners below, as a known residual. MapNG patches 0008 (UK junctions) and 0009 (road snapping keeps shared nodes) are now in `patches/mapng`. Give Way lines went from 35 to 154. All 6 roundabout entries got 1003.1 lines. Kerb radii are now 6 m and 10 m (Creating Places). The new junction check (`--only junctions`, `docs/junctions.md`) fails on one kind only: 20 of 226 corners are under 4 m, where a house near the corner splits the sidewalk. The build `H:\BelfastData\mapng\t404\out\belfast_slice.zip` passes G3 (10 of 10, run 2026-11-18_133155) and supersedes i007 in the QA profile. It also includes T-407's signal fix (signal check 0 findings, i007 had 6). Kerb check: 1 finding at the 0.20 m limit on Woodland Manor (958, 588), off the routes. Steps are 98, as on i007. A new tiny scrape at (-249, -138) on lady-ishbel-loop-reverse is unexplained. No frames have been judged and nothing has been seen in VR. **Patch numbering:** `loop/T-406`'s own 0008 to 0010 now clash with dev's 0008 and 0009. Renumber them to 0010 to 0012 and rebase when T-406 resumes, and its 0010 should read `UK_CORNER_RADII`. **Ready next:** T-309, T-406 (rebase first), T-409, T-410, T-310.

**18 November, evening (T-406 at opus xhigh).** `loop/T-406` is rebased onto dev (its patches are now 0010 to 0012; 0012 reads `UK_CORNER_RADII`) and has two new MapNG patches: 0013 (a side road's approach to a junction starts at the through road's cross grade) and 0014 (width in the decal merge key). Build `H:BelfastDatamapng	406foutelfast_slice.zip`: the widths Done-when is met (145 of 158; every high and medium DfI way within 0.75 m), the Lady Ishbel bump is 6.1 (was 8.3), steps 78. It is still `blocked` and NOT merged: the drive gate passed 1 of 2 runs (`haddo-woods-loop` hit a kerb at (-297, -159) where the AI leaves a bend 0.45 m wide on a 6 m street), and the junction check regresses against dev (a roundabout entry unmarked at (450, 872), 4 Give Way lines on a priority road, 2 mouth faults). The QA profile still holds t404. Branch not pushed. You chose an AI kerb margin.

**18 November, night (T-406 second pass, opus xhigh).** T-406 is `done` and on `dev`. MapNG patches 0015 (the AI path of a narrow two-way kerbed street sits 0.5 m inside each kerb; only the `_ai` roads change, terrain and paint identical), 0016 (a T junction whose public side road goes straight on keeps its vertex) and 0017 (a P-shaped loop is split at its own node) are in `patches/mapng`, so dev's series is 0001 to 0017. The build `H:BelfastDatamapng	406ioutelfast_slice.zip` supersedes t404 in the QA profile: widths 145 of 158, drive gate passed twice (runs 2026-11-18_211606 and 2026-11-18_212543: 10 of 10, 0 scrapes, worst bump 6.1, no console errors); routes match its graph. Junction check: 4 short kerb corners (was 20) and one finding at Old Milltown Road (-771, 613) that is the check, not the map: its 3.0 m test for a line on the priority road misses a 12.2 m arm by about 5 cm. The kerb check (82) and step check (150) went up only because they now measure 0.5 m nearer the kerbs on the 348 streets that got an `_ai` road; treat t406i as their new baseline. The Haddo Woods bend still has about 0.37 m to the kerb (no contact in four runs). The main checkout is on `loop/T-406` (same code as dev) with patches 0001 to 0017 applied. **Needs you:** whether the junction check's 3.0 m tolerance should scale with the arm's half width. **Ready next:** T-309, T-409, T-410, T-310; low priority, the Milltown Road dip between the carriageways at (-42 to -53, 332 to 340) (bumps 5.5).

**9 December 2026 (orchestrated: you asked for agents and for Qwen wherever it fits).** You changed decision 2: the PC is not left on overnight and you start every session, so the 09:00 to 18:00 rule is gone and nothing is scheduled. `tools/gamectl.py` no longer checks the time (exit code 3 retired), and neither do the drive suite, junction sweep, eval planting, AI rules, agent files or skills; every other guard stays (refuse if BeamNG runs, GPU lock, QA profile only). T-309 became a QA run you start by hand: `qa\run_qa.ps1` (or `/qa`), about an hour, no LLM, Qwen judges G4; details in `docs/qa_run.md`. First run (`H:\BelfastData\qa_run\runs\2026-12-09_210550`, built from `dev` content): G0 fail on the known baseline (321 findings, 53 high), G1 and G2 pass, G3 10 of 10 routes, G4 0 findings (22 frames in the review queue); nothing left running. Its build (sha256 `daf586b7...`) is now in the QA profile; t406i (`695519a7...`) is kept in `H:\BelfastData\qa_run\previous\`. Issue cards now go into the run folder, never into a checkout: this run's 278 new cards (mostly the G0 lint baseline) are in its `issues\`, none committed. `loop/T-309-sched` is dropped. **Needs you:** whether the G0 lint baseline should become cards at all (278 cards for accepted residuals) or triage should file them as accepted. **Ready next:** T-310 (regression gate, now unblocked), T-409, T-410; low priority, the Milltown Road dip.

**13 December 2026 (orchestrated, one builder agent).** T-310 is `done` and on `dev`. `qa/regress.py` compares a QA run's metrics (gate words, G0 counts per kind, G1 console errors, G2 probe failure rates, G3 routes, events, worst bump and deviation, G4 findings) with `qa/accepted/belfast_slice.json`, seeded from run `2026-12-09_210550`. Anything worse blocks (exit 10). G0 is judged on counts, so the known 321/53 baseline stays allowed. `run_qa.ps1` has a `regress` stage before the digest; the verdict goes into `summary.json` (`regression`) and `DIGEST.md`, and the run's own exit code is unchanged. A new run becomes the bar only by `regress.py accept` plus a commit. `tests/qa/test_regress.py` plants nine regressions and all are blocked. Not yet seen: the stage in a full run (only `-DryRun`). The bump tolerance of 0.3 m/s2 may prove too tight once real runs vary. **Ready next:** T-409, T-410; the first full QA run should confirm the regression stage; low priority, the Milltown Road dip.

**13 December 2026, evening (T-409, one builder agent).** UK road signs are on `dev` (MapNG patch 0018, so dev's series is 0001 to 0018; `pipeline/uk_signs.py`, `rules/uk_signs.yaml`, `docs/uk_signs.md`). Faces are the DfT's own images from gov.uk, fetched at build time into `H:\BelfastData\signs\dl\` (sha256 pinned, never in git), on plates and posts of our own (`_cubewood`). Italian and km/h signs are gone; mph signs come only from mapped limits. New static check `--only signs`: 0 findings on 272 plates. The full QA run `H:\BelfastData\qa_run\runs\2026-12-13_194300` on `loop/T-409` passed G1 to G4 (G3 10 of 10). Its regression check passed, the first real run of that stage: 34 metrics, none worse. Its build (sha256 `ecb354ee...`) is now in the QA profile. Two earlier attempts hung at game start (audio device, then the graphics driver) under Remote Desktop; the third started normally. T-409 is `done`: at 1280x720 and the manual's sizes, Qwen read 19 of 22 signs at 20 m (22 of 22 cropped); the misses are both roundabout signs and one road humps sign, 22 to 30 px wide, and you accepted that on 13 December. Also open: one unattributed `dds load keeps failing for texture ,` warning in the builder's run; the NI 1997 diagram numbers are unverified; chevron boards dropped (no DfT image). The new run was not made the accepted bar (`regress.py accept` is yours to call). **Ready next:** T-410; low priority, the Milltown Road dip.

**14 December 2026 (T-410, orchestrated, one builder agent).** Bus lane, cycle lane and kerbside yellow lines are on `dev` (MapNG patch 0019, so dev's series is 0001 to 0019; `docs/bus_cycle_kerbside.md`). They are read from OSM tags (`busway:*`, `bus:lanes*`, `share_busway`, `cycleway*`, `parking:*:restriction` and the older `parking:condition:*`) and painted with the existing `uk_*_cubewood` materials, so there is no new material. New rules in `rules/uk_markings.yaml`: `cycle_lane_1049b` and `cycle_lane_advisory_1004` (NI diagram for the mandatory cycle lane line unverified). New static check `--only lanemarks`: per tagged way and side, the tagged length against the painted length, with an allowance for the cuts at side roads, plus `duplicate-object-name` over the whole level. The Slice has none of these tags: its t410 build has the same decals as t409, and the static checks give 321/53 on both. Tested on a city_south export (`H:\BelfastData\mapng\t410\city\`, 2 km around Saintfield Road): 7 tagged bus lane sides, 1253 m tagged, 1030 m painted, 0 findings. The shortfall is the cuts at side roads, and one 8 m way between two junctions loses its line entirely. A first version gave cut pieces in different road folders the same name; that is fixed and now checked. Not done: yellow boxes (OSM tags them `road_marking=restriction` with `pattern=crosshatch`, but MapNG's fetch does not ask for `road_marking`, so it is unknown whether Belfast has any mapped), the BUS LANE legend and cycle symbol, lane-start tapers, `lanes:bus` and `lanes:psv`. Kerbside yellow lines and cycle lanes are tested on fixtures only, as city_south has no such tags. Nothing has been seen in the game: the new lines exist only in the city_south test build. Distances without a source (bus lane line 3.0 m in, cycle lane 1.5 m, yellow lines 250 mm from the kerb) are listed in the doc. The builder reports that overpass-api.de refused its query and called this IP banned; the pinned extracts are unaffected. **Needs you:** for boxes, widen the OSM fetch to `road_marking=*`, or place them only from evidence-backed entries in `data/overrides/`. **Ready next:** T-414 (asset licence register), T-405 (osm2streets spike); low priority, the Milltown Road dip. T-204 stays `todo` (LiDAR covers 2.9% of the Slice).

**14 December 2026, evening (I-009, one builder agent).** You chose to widen the OSM fetch for yellow boxes. `road_marking` ways are now in MapNG's `OSM_FILTER` (patch 0020, so dev's series is 0001 to 0020) and in the pinned cuts (`cut_recipe` 2): the slice and city_south cuts are byte-identical, `full` gained one way. The pinned extract (OSM of 12 November) has exactly one `road_marking` feature in Belfast: way 623116761 at (54.6004, -5.9357), `road_marking=box_junction`, which its mapper notes was drawn for imagery alignment; the other 38 in the file are in the Republic. A closed way tagged `box_junction`, or `restriction` + `crosshatch` with `reason=junction` (or `colour=yellow` and no reason), is painted as diagram 1043: a 200 mm border just inside the outline and 150 mm diagonals at 90 degrees, clipped to it, in `uk_solid_yellow_cubewood` (no new material; the `box_hatch_1043` strips cannot be clipped to a polygon and stay unused). Rules and the extract counts: `docs/yellow_boxes.md`. On a 2048 m test build around the box (`H:\BelfastData\mapng\i009\belfast_i009_box.zip`) the new yellow-box part of `--only lanemarks` gives 0 findings: 45.1 m outline, 4 border pieces 0.1 m inside it, 13 diagonals. The Slice build has the same DecalRoads as T-410's and static checks 321/53, no kind worse. The box was seen in the game the same evening (QA profile, test zip added for the run and removed after; frames in `H:\BelfastData\mapng\i009\frames\2026-12-14_193515\`): border and diagonals draw cleanly on the road at the Millfield / Francis Street signals, plain from the driver's seat at 8 to 10 m; 0 console errors beyond the baseline, none of ours among the warnings. The area adds 153 `WaterBlock` warnings for city-centre fountains (MapNG water, not queued). **T-410 found wanting:** the same test build is the first city-centre area with bus and cycle lanes, and T-410's lane lines give 42 findings there (I-010). T-410's pass holds only for the Slice and city_south. **Ready next:** T-414, T-405; I-010 when a larger area is built; low priority, the Milltown Road dip.

**14 December 2026, night (T-414, one session).** The asset licence register is on `dev`. Each candidate's licence was read on its own page: Poly Haven, ambientCG, Kenney and KayKit are CC0; Quaternius is CC0 or its own QAL licence, kit by kit (QAL is refused); BlendSwap's UK street signs are CC0; the Sketchfab kiosk is CC BY 4.0; the Commons flags are public domain, which is not CC0, so they are not registered (T-416 draws its own). `data/assets/manifest.json` registers 7 CC0 textures for T-418: two red bricks, a fine render, a coarse roughcast for pebbledash, slate and concrete roof tiles from Poly Haven, and Plaster 001 from ambientCG. That is 19 files, 16 MB, in `H:\BelfastData\assets\`, with Poly Haven's MD5 matched and SHA-256 pinned. `pipeline/assets.py check` is the Done-when check (allowed licences, credit lines, hashes, no asset file tracked): PASS, 0 findings. `CREDITS.md` gains an `assets` section; only assets marked `in_level` go into the level credits, and none is yet. `data/assets/stock.json` lists 38 stock game paths to reference rather than copy: bollards, lamp posts, front-garden walls with railings, gates, guard railing, flag poles, pennant strings, bus shelters, bins, and brick, render, slate and tactile-paving textures. All 38 were found in the game's zips. Kenney, Quaternius and KayKit are licence-clean but stylised, so none is registered. Verdicts per candidate: `docs/asset-survey.md`. Not done: nothing has been placed or seen in the game. Untested: whether shapes from other levels' zips keep their materials in ours (T-416 to T-418). The game has no UK pillar box, pebbledash texture or UK flag. **Ready next:** T-415 (your content policy), T-405; I-010 when a larger area is built.

**14 December 2026, night (T-415, your decision).** You chose a realistic Belfast: real murals on their real walls, political ones included, and flags by area (decision 8 in section 4). T-416 now draws its zones by community (the Shankill loyalist, the Short Strand nationalist), and T-419 now places real murals from photos, never Google; the pictures stay out of git and the level stays private. Paramilitary flags: yes, where they are really flown, each place backed by a photo (answered the same night).

**14 December 2026, late (T-405, one session).** Verdict: **do not add osm2streets**. MapNG stays the generator with no part replaced (decision 001 unchanged). On your OK, osm2streets `fc119c47` (2 Oct 2025, the current `main`) was read and then built from source. It used a minimal Rust 1.100.1 install and the crate versions pinned in its own lock file. Its git dependencies were fetched as archives at their pinned commits. Everything sits in `H:\BelfastData\spikes\t405` (1.6 GB, mostly toolchain, crates and build output, safe to delete) and nothing went on PATH. It ran on the pinned OSM against the t409 Slice build at five junctions: Hospital Road / Milltown Road, Milltown Road / Belvoir Road, the Hospital Road / Newtownbreda Road fork, the C302 roundabout and Old Milltown Road / Belvoir Drive. Results:
- Fed the same DfI widths, its road and junction polygons cover 69 to 87% of the paving MapNG lays inside its kerbs. The corner splays and the wedges where carriageways split stay bare ground, and it has no kerb returns.
- It splits Hospital Road / Milltown Road (13 OSM junction nodes) into 19 polygons; its dual carriageway mode gives 23.
- It infers no Give Way line. It drew 7 stop lines for 20 signal nodes, where MapNG has 33 lines in the same frames. At Old Milltown Road it has no stop line near MapNG's two in-junction lines.
- Without width tags every lane is 3.0 m.
- It drops closed loops.
- Its one gain is a planar layout where MapNG's decals overlap by 423 to 1,204 m² per junction, and no defect is known from that overlap.
Verdict, tables and how to re-run: `docs/spikes/osm2streets.md`. Spike scripts and the 40-line driver: `docs/spikes/osm2streets/`. Pictures: `H:\BelfastData\spikes\t405\final\dfi\*_pair.png`. Not done: no game run (nothing in the level changed), and there is no ground truth for kerb lines or islands, so the coverage figures measure difference, not accuracy. Reopen if T-105 finds junction surfaces or overlapping decals wrong, or a larger area shows junction faults MapNG cannot be patched for. Seen in passing, not queued: 7 of the Slice's 14 Italian zebra-stripe decals (`italy_road_markings_zebra`, `jm_zebra_*`) sit at signal crossings (OSM `crossing=traffic_signals`), where UK paint is studs, not stripes (`docs/uk_decals.md` keeps MapNG's zebra). **Ready next:** T-417 (street props; T-409 and T-414 are done); I-010 when a larger area is built; low priority, the Milltown Road dip.

**Needs you**

- Confirm the test centre position. OSM has no feature for the Hydebank centre or BT8 8JL, so `belfast_slice` is centred on the middle of Hospital Road (54.5428, -5.9300).
- T-102 was marked done with 806 of 812 MapNG unit tests passing. The six failures are Windows environment problems (path bug, a dependency missing from the lockfile, CRLF checkout), none in export code. Reopen it if that is not acceptable.
- Say when the slice and the flag-this-spot mod should go into your normal `mods` folder (T-105). Both are in the QA profile only.

**What M1 found so far**

- MapNG review: go, with conditions that `tools/mapng_export.py` enforces (no satellite or Google content, hosts blocked on export, UK country rules served). Without the rules file the export comes out as USA, right-hand traffic.
- `belfast_slice` (2048 m, 1 m/px, 72 MB) lints with 0 errors, loads in 17.7 s with no errors of its own, and has white markings and left-hand road rules. Elevation is 30 m Terrarium, so the terrain is coarse until M2.
- Baseline fails: sidewalk probes 7/247 (2.8%, limit 2%); drive test 8 of 12 routes completed, 4 crashes, two bumps over 7 m/s2. Sites are in `docs/spikes/baseline.md`.
- AI traffic works on the slice and keeps left (44 of 44 two-way samples on Hospital Road and Purdysburn Road). The fatal Lua error T-104 saw (`graphpath.lua:268`) came from switching a car to traffic mode after a scripted drive, not from the level (I-001, `docs/spikes/ai-graph.md`). Roundabouts, one-ways and junction turns under AI are still unchecked.
- UK gaps in MapNG: km/h speed signs only, Italian sign meshes, anticlockwise roundabout sign, no mini-roundabouts, box junctions or give-way markings. Biome is still "East Coast USA".
- Route drive suite (T-302, `docs/drive_suite.md`): `qa/drive_suite.py run --gate` drives 10 named routes from a provisional start on Hospital Road in about 8 minutes, unattended. First run: 7 of 10 completed, G3 fails. Crashes at (-211,-93) (Lady Ishbel Avenue right turn, two routes) and (194,284) (Hospital Road / Newtownbreda Road, the same junction T-104 crashed at). The crashes happen only when the AI follows its lane; MapNG-style scripted driving got through both. Causes are not established, and bumps near the 7 m/s2 limit vary between runs.
- Flag-this-spot key works on the QA profile (F9, records in `flagspot\flags.jsonl` in the user folder). Untested in a headset.

**What M0 found**

- BeamNG's built-in MCP works: 102 tools, localhost only, about 6 s from launch to ready. `-windowed` and `-fullscreen` crash this build; the default window is already 1280x720.
- `tools/gamectl.py` starts, loads a level, screenshots and stops the game safely. `tools/vlm.py` drives Qwen. They share `H:\BelfastData\gpu.lock` so the two never overlap.
- The game and Qwen cannot run together on this PC. System RAM (31 GB) is the limit, not video memory. QA stays turn-based, and T-805 would have to be turn-based too.
- Qwen takes about 10 s per frame on small frames (about 33 s on full sweep frames) and its reasoning effort cannot be set. Accuracy is measured in `docs/spikes/vlm-eval.md` (T-306).

**Loose ends from M0**

- The loop kit's slash commands (`/next-task`, `/status` and the rest) were walked through by hand, never run as real commands. Try `/status` once in a new session.
- The guard-rail hook was tested with sample input, not in a live session. It reads command text, so a script that builds a path or flag at run time is not caught.
- Re-tagging a blocked task and adding Inbox rows are hand edits to this file.
- Gate G1 needs a baseline: a clean stock level already logs two errors of the game's own.

This file is the plan and the work queue. The loops described in [GUIDE.md](GUIDE.md) read the tables in section 7 and change the Status column, so please keep their layout.

## 1. Goal

Build a BeamNG.drive map of Belfast that you can drive in VR to practise for the Northern Ireland car test. The roads need to be right. Buildings only need to make it look like a city.

The first target is the area around your test centre. The map then grows outwards as far as VR performance allows.

Road accuracy is measured rather than judged by eye alone:

| What | Target | How it is checked |
|---|---|---|
| Connections | Every public road in the map area exists, joins up, and has the right one-way direction | Automatic comparison with OpenStreetMap (OSM) |
| Position and width | Road follows its mapped line. Width within 0.75 m of the Department for Infrastructure (DfI) figure where one exists | Automatic |
| Lanes and markings | Correct lane count, UK line patterns, give-way and stop lines in the right place | Automatic rules, then image checks |
| Junction control | Traffic lights, roundabouts, mini-roundabouts and crossings where they really are | OSM and DfI data, then street photos |
| Height | Road within 0.5 m of LiDAR ground height, except on bridges | Automatic |
| Speed limits | Correct per road, shown in mph | Automatic |
| Drivability | BeamNG's AI drives every route with no crash, no getting stuck and no falling through | In-game drive tests |
| VR comfort | Holds your headset's frame rate on the routes | You, in the headset |

A simulator helps with knowing the roads and reading junctions. It does not replace lessons, and the DVA does not publish its test routes, so the practice routes here are informed guesses.

## 2. What the research found

Several of these change the idea you started with.

| # | Finding | What it changes |
|---|---|---|
| 1 | **BeamNG 0.40.4 ships its own MCP server** (`lua/ge/extensions/mcp/` in your install). The `-enablemcp` launch option starts it at `http://127.0.0.1:29292/mcp`. It has about 80 tools, including `run_lua`, `drive_to`, `get_navgraph`, `raycast`, `get_electrics`, `get_vehicle_damage`, `screenshot_image` and `load_level`. MapNG's test scripts use this same address, and your saved settings do not turn it on. | This becomes the main QA interface. It needs no DLL injection and gives exact measurements rather than pixels. |
| 2 | `llm-game-automation-mcp` injects a DLL into the game. It is six days old, BeamNG is not among its tested games, its prebuilt binaries are unsigned, and its own road-driving results are modest (GTA V car: 6 of 11 arrivals). BeamNG's EULA bars reverse engineering and circumvention (section 4.2) and does not mention injection either way. | Kept as an optional late extra (T-803, T-804), built only from reviewed source. Nothing depends on it. |
| 3 | **Google's Maps MCP has no Street View.** "Maps Experience agent tools" has five tools: `search_places`, `compute_routes`, `lookup_weather`, `resolve_names` and `resolve_maps_urls`. Street View is a separate API, and Google's terms (section 3.2.3) forbid scraping and creating content from Google Maps content, with tracing roads and building terrain models as named examples. | Google is left out of the loop. Street-level checks use Mapillary photos (CC BY-SA) and official NI data instead. See decision 4. |
| 4 | **MapNG** (MIT licence, version 0.2.11 released 8 November 2026) already exports complete static levels for BeamNG 0.40: terrain, roads with markings, signals, signs, pavements, bridges and AI traffic. It accepts a custom `.osm` file and custom elevation, has a headless export script, and has in-game probe and drive tests. | MapNG becomes the generator, so we do not write one. Our work is Belfast data, UK rules, road fixes and the QA loop. |
| 5 | BeamNG.Earth and EarthNG generate the world as you drive. EarthNG's own rules exclude static export. | Streaming is the wrong shape for one fixed city that has to hold VR frame rates. Both are MIT and stay as references: BeamNG.Earth for engine measurements and UK marking dimensions, EarthNG for road-audit ideas. |
| 6 | **Northern Ireland publishes very good open data** under the Open Government Licence: a 0.5 m LiDAR ground model of Belfast City (2006), York Street LiDAR (2012), the OSNI 10 m terrain model, DfI Highway Network, DfI Carriageway Details (widths and surfaces) and Controlled Pedestrian Crossings. | Heights and widths can come from official data. OSM has a width tag on only 0.4% of road length. |
| 7 | Size check on an 8.2 km square over south and central Belfast: 841 km of public road plus 455 km of service roads, 1,132 traffic-signal nodes, 80 roundabout ways, 35 mini-roundabouts and 110,493 buildings. West Coast USA has about 148 km of drivable road and 22,000 static objects. | The full square has several times West Coast USA's road length. The map grows in steps: 2 km, 4 km, then 8 km if performance allows. |
| 8 | OSM tag coverage on those roads, by length: `maxspeed` 65%, `lanes` 38%, `turn:lanes` 0.8%, `width` 0.4%. | Lane arrows are the biggest gap. Corrections start with roads near your test centre. |
| 9 | Only one terrain block has collision (BeamNG.Earth, measured on 0.39.4). Terrain import accepts 128 to 8192 px. 4096 px at 1 m is proven by official maps. 8192 px was not tested by BeamNG.Earth. | T-701 measures this on your install before we commit to 8 km. |
| 10 | Your PC has an RTX 4090 (24 GB), 31 GB RAM and 563 GB free on H:. Your local model is **Qwen3.8 27B**, which LM Studio reports as vision and tool capable (17.7 GB file). Game and model together will be tight on video memory. | QA captures frames first, closes the game, then judges them. LM Studio is enough, so Ollama is not needed. |
| 11 | BeamNGpy needs BeamNG.tech, and this install does not contain its `tech` Lua module. The game's OSM and SUMO import window only appears with a BeamNG.tech licence, and its importer does not build real junctions. A code comment in the game says `-headless` should not be used. | None of these are used. QA needs a real game window, so full runs happen at night. |
| 12 | The NI test is about 40 minutes with independent driving, one reversing exercise (around a corner, turn in the road, or reverse park), an emergency stop, and up to 15 driving faults allowed. | M6 is built around these. |
| 13 | The Ibishu Covet config `15le_M` in your install is a right-hand-drive 5-speed manual. | It is the default learner car. |

## 3. How it will be built

```text
OSM snapshot (pinned) ---+
Our fixes (overrides) ---+--> Belfast inputs --> MapNG (pinned) --> UK rules --> Level zip
DfI widths and crossings +                                                         |
NI LiDAR ground model ---+                                                         v
                                                                     Throwaway QA game profile
                                                                                   |
   Scripts --> AI drive tests --> Local Qwen image checks --> Street photo checks --> You in VR
```

**Design decisions**

- **A static, baked level.** One terrain block with its origin at the centre of the square, so nothing is far from the origin.
- **Roads built the way official maps build them.** DecalRoads (strips the engine drapes over the terrain) for surfaces and markings, and static meshes for bridges. MapNG already works this way.
- **Grow in three steps.** Slice (2 km square around your test centre), City South (4 km), Full (8 km, covering both Belfast test centres and the city centre, if T-701 allows). Balmoral and Hydebank are about 4.1 km apart.
- **Data precedence.** Official DfI and OSNI data first, then OSM plus our fixes, then Mapillary photos as evidence for a fix, then rule-based defaults. Google content is never a source.
- **Fixes survive rebuilds.** Corrections live in `data/overrides/`, keyed by OSM way ID and version, each naming its evidence. They are reapplied on every build. A fix whose road has since changed in OSM is flagged, not silently applied.
- **Cheapest check first.** Scripts, then the local model, then Claude, then you.
- **One game at a time.** A lock file serialises everything that launches BeamNG. Tests use a throwaway profile and never touch your normal one.

**Repository layout**

```text
config/          map areas and settings
data/overrides/  our road fixes (committed)
third_party/     MapNG at a pinned commit
rules/           UK markings and signs
pipeline/        data steps
qa/              checks, drive tests, image judge, QA run
tools/           game control, task queue, local model helper
issues/          QA issue cards, text only
reports/         daily digest
docs/            spikes and decisions
H:\BelfastData\  downloads and builds, not in git
H:\BeamNG-QA\    throwaway game profile for tests
```

## 4. Decisions for you

**Answered 10 November 2026 (T-001):** decision 1 = **Hydebank**. Decision 3 = **yes**, loops may push to `dev` and open pull requests (`main` is still never pushed by a loop). Decisions 2, 4, 5, 6 and 7 = the defaults below.

**Answered 14 December 2026 (T-415):** decision 8 = **realistic**: real murals, political imagery and flags as they are in each area. Paramilitary flags too, where they are really flown (answered the same night).

| # | Decision | Default | Why it matters |
|---|---|---|---|
| 1 | Which test centre? | **Chosen: Belfast (Hydebank), 4 Hospital Road, BT8 8JL.** The other is Belfast (Balmoral), 66 Balmoral Road, BT12 6QL | Sets the first map area |
| 2 | Does this PC also run your day job? | **Changed 9 Dec 2026:** the PC is not left on overnight and you start every session, so the game may launch at any hour; nothing is scheduled. (Was: no game launch 09:00 to 18:00) | The game uses the GPU and opens a window |
| 3 | May the loops push to `dev` on GitHub and open pull requests? | **Yes (answered).** `main` is never pushed by a loop | Unattended work needs somewhere to land |
| 4 | Leave Google Maps out? | Yes | See finding 3. Say so if you want it added as a lookup-only tool for things like place names |
| 5 | Private use or public release? | Private. The repo is public, so it holds code and fix data only, and the level zip stays on your PC | Public release adds licence and polish work (T-802) |
| 6 | Learner car | Manual right-hand-drive Covet | Affects T-601 |
| 7 | `llm-game-automation-mcp`: still wanted? | Optional, at the end, after a code review | See finding 2 |
| 8 | Content policy for murals, political imagery and flags (T-415) | **Chosen 14 Dec 2026: a realistic Belfast.** Murals are the real ones on their real walls, political and paramilitary murals included, as they stand. Flags follow each area as it is: Union Flags and Ulster Banners in loyalist areas, Irish tricolours in nationalist areas, few elsewhere. Zones follow the communities, not the compass: the Shankill is loyalist although it is in west Belfast, and the Short Strand is nationalist although it is in east Belfast. Density per zone comes from evidence (your photos, Mapillary), with a note per zone. Mural pictures come from your own photos first, then Mapillary or Wikimedia Commons, never Google (decision 4). Paramilitary flags (UVF, UDA, IRA and similar) are placed where they are really flown, each place backed by a photo, never as a default for a zone | Murals are the artists' copyright (UK freedom of panorama does not cover 2D works), so mural pictures never go in git or in `data/assets/manifest.json`; they stay in `H:\BelfastData\murals\` and the level that carries them stays on your PC (decision 5) |

## 5. Who does what

Model choice follows Anthropic's [choosing a model](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model) guide. It names Opus 5.5 as the starting point for most workloads, Sonnet 5.5 for everyday coding and agent work, Haiku 5.5 for the lowest cost and latency, and Fable 5.1 for when Opus at higher effort still falls short. It also says effort is often a better lever than changing model, and that a good evaluation set is the most important step.

Most tasks here are tagged Sonnet rather than Opus because they are tightly scoped and you asked to keep token use down. A tag gets raised if the task keeps failing (see Escalation below).

### 5.1 Tiers

| Tag | Model | Price per million tokens (in / out) | Used for | Default effort |
|---|---|---|---|---|
| `script` | No LLM | Free | Anything deterministic: builds, checks, metrics, digests | n/a |
| `local` | Qwen3.8 27B in LM Studio | Free | Judging screenshots, comparing photos, sorting logs | low or medium |
| `haiku` | Claude Haiku 5.5 (`claude-haiku-5-5`) | from $0.10 / $0.50 | Dispatching tasks, triage, tidy-ups, simple scripts | medium |
| `sonnet` | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | $2 / $10 | Most implementation | high |
| `opus` | Claude Opus 5.5 (`claude-opus-5-5`) | $4 / $20 | Design, junction geometry, working inside MapNG's very large export code, reviewing third-party code | medium, or xhigh for the hardest tasks |
| `fable` | Claude Fable 5.1 (`claude-fable-5-1`) | $10 / $50 | Escalation only. No task starts here | high |
| `you` | You | Your time | Decisions, accounts, VR drives | n/a |

**How tasks reach the right model.** One dispatcher runs on Haiku 5.5. It asks `tools/next_task.py` for the next ready task, then hands it to a Claude Code agent pinned to that task's model and effort (T-010).

**Escalation.** If a task fails its Done-when check twice, raise the effort first, then move it up one tier, and note why in the task. Fable is allowed only after Opus at xhigh has failed.

### 5.2 Recurring jobs

| Job | When | Tier |
|---|---|---|
| Lint and static checks | Every build | `script` |
| In-game surface probes and AI drive tests | Each QA run | `script` |
| Junction screenshot judging | Each QA run | `local` |
| Sorting game log messages | Each QA run | `local` |
| Street photo comparison | Each QA run on changed junctions, all route junctions when you ask | `local` |
| Exploratory play-test, if T-008 shows it fits in memory | Weekly | `local` |
| Writing the digest and issue cards | Each QA run | `script` |
| Reading the digest and updating the queue | Each morning | `haiku` |
| Frames Qwen cannot decide (capped at 20 a night) | When they occur | `sonnet` |
| Architecture and plan review | Weekly | `opus` |

## 6. Quality gates

| Gate | Runs | Passes when |
|---|---|---|
| G0 Static | Every build, no game | MapNG's level linter reports 0 errors. All public roads present, one-way directions match, road heights within 0.5 m of LiDAR off bridges, object counts within budget |
| G1 Load | In game | Level loads within 5 minutes, no errors from our mod in `beamng.log`, no physics instabilities |
| G2 Surface probes | In game | Downward rays land on the expected surface. Failures at most 2% per kind (MapNG's default), at most 0.5% on practice routes |
| G3 Drive tests | In game | Every route completes with no crash, stuck, airborne or off-route event, and vertical bumps under 7 m/s² (MapNG's defaults) |
| G4 Image check | Local Qwen | No open high-confidence defects on route junctions, using the thresholds set in T-306 |
| G5 Street truth | Local Qwen and Mapillary | Lane count and junction control match on at least 95% of route junctions that have usable photos |
| G6 VR | You | A 20-minute drive feels right, and your flagged issues are closed or accepted |

A build that passes G0 to G5 on `dev` is a release candidate. It merges to `main` only after you pass G6.

## 7. Milestones and tasks

Status values are `todo`, `doing`, `done` and `blocked`. For Where, `any` needs no game, `game` needs BeamNG running, `gpu` needs the local model and `you` needs you.

A task is ready when its status is `todo` and everything in Needs is `done`.

### Inbox

New requests land here. The dispatcher takes them before the milestones.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| I-001 | done | Diagnose why AI traffic does not move on `belfast_slice`: fatal Lua error `graphpath.lua:268` edgeList nil (edge 3230) from `mapmgr.lua:281`, near (-122,109). See `docs/spikes/baseline.md` | opus | high | game | T-104 | Cause and proposed fix in `docs/spikes/ai-graph.md` |
| I-002 | done | Pinned OSM cut drops most crossing nodes: add `highway=crossing` and `crossing=*` to `NODE_TAGS` in `pipeline/osm_pin.py`, recut the three squares, update `data/sources/osm.json`, rerun `pipeline/dfi_crossings.py` and refresh `docs/dfi_crossings.md` (found by T-206; its mismatch list is candidates only until this is done) | sonnet | medium | any | T-206 | Slice cut contains every OSM crossing node in the square, rebuild still byte-identical, mismatch list regenerated |
| I-003 | done | UK markings textures fail to cook: `uk_paint_white_cubewood_b.color.png`, `uk_flat_cubewood_nm.normal.png` and `uk_paint_cubewood_r.data.png` in `uk_markings_cubewood` are 8x8, and the game's TextureCooker wants a power of two of at least 16x16 (3 console errors in drive run `2026-11-14_231106`, found by T-311). Write them at 16x16 or larger (note: Code fixed 14 Nov (pipeline/uk_decals.py writes 16x16). Left: confirm on the next export and level load) | haiku | medium | game | T-403 | A level load on the QA profile logs no TextureCooker error for these files |
| I-004 | done | Two repeatable drive-suite crashes on the T-413 build (runs `2026-11-14_225258` and `2026-11-14_231106`): (141, 276) on `hospital-road-ne-back`, straight at 13 m/s with no braking through a fork of one-way slip carriageways; (-196, -146) on `lady-ishbel-loop-reverse`, braking and turning at Hospital Road / Lady Ishbel Avenue. Find each cause from telemetry, level data and the static checks before launching the game | opus | high | game | T-311 | Cause of each crash named with evidence, and a fix or a task for it |
| I-005 | done | MapNG patch: kerb faces come out 0.40 m tall where the design is a 0.15 m top on a 0.25 m face (`beamngSidewalks.js:30-31`); a quarter of faces in the slice are 0.40 m. Find the code and cap the kerb top at 0.15 m above the road beside it. Cause of the crash at (141, 276), `docs/spikes/drive-crashes.md` (note: Patch 0006 merged: kerbs over the road 27 to 2, none on navigation roads; drive suite 10 of 10, G3 pass. Left: 0.30 m at (-277,821) and 0.23 m at (635,172), both service roads (driveway dip width, footway past a dead end)) (note: 15 Nov: both leftover kerbs were check artefacts; the kerb check now measures a face over the ground beside it on the lane side, within 0.5 m of a lane. i007 build: kerbs 0, full suite 10 of 10, hospital-road-ne-back clean through x 131 to 148. No patch 0008) | opus | high | game | I-006 | The I-006 kerb check finds no face top over 0.20 m beside a lane edge, and `hospital-road-ne-back` passes x 131 to 148 |
| I-006 | done | G0 static check: list kerb faces taller than 0.20 m within 0.5 m of a drivable lane edge, with x, y and height (`qa/static_checks`) | sonnet | medium | any | T-301 | The check reports the 0.37 to 0.40 m face at x 131 to 148 on the T-413 build and has a unit test |
| I-007 | done | MapNG or AI: where 3-lane one-way `Hospital_Road_26` forks into the 1-lane slip `Hospital_Road_12` (no `_ai` road), the AI keeps a 3-lane offset for 50 m. Give the slip an `_ai` road with close nodes, or fix the lane count before the fork (`docs/spikes/drive-crashes.md`) (note: 15 Nov: MapNG patch 0007 gives a branch off the outer lanes a short AI lead-in road, so the navgraph keeps a node 10 m past the fork. Run 2026-11-15_165533: car 0.39 m from the slip centre (was 1.79 m), no scrape. Full suite 2026-11-15_165700 on the i007 build: 10 of 10, G3 pass, no console errors. Step check reads 98 (25 on navigation roads) against 96 (23) with an identical terrain file: the lead-in roads are measured 0.4 m wider) | opus | high | game | I-004 | A rerun shows the car within 0.5 m of the slip centre 10 m past (150, 280) |
| I-008 | done | Lady Ishbel Avenue / Hospital Road: the GPXZ data drops 3.3 m in 12 m (x -203 to -191) and the car scrapes in the dip (damage reading at (-196, -146), no damaged part). Check the drop against OSNI open height data (no Google). If an artefact, flatten it with an override that names its evidence; if real, limit the slope MapNG grades into the junction mouth (note: 15 Nov: the drop is real per OSNI 10 m (3.37 m in 12 m, a continuous escarpment; no second source reaches the site), so no override. Rerun 2026-11-15_162356 on the i005 build: route completes, G3 pass, one scrape at (-196, -146). Optional follow-up: ease the vertical curve at the junction mouth in MapNG) | sonnet | high | any | T-203 | The drop is confirmed or refuted with a named source, and `lady-ishbel-loop-reverse` completes |
| I-009 | done | Yellow box junctions from OSM: add `road_marking` ways to MapNG's `OSM_FILTER` (MapNG patch) and to the copy in `pipeline/osm_pin.py`, recut, update `data/sources/osm.json`; paint diagram 1043 inside each mapped box (`road_marking=box_junction`, or `road_marking=restriction` with `pattern=crosshatch` and `reason=junction` or `colour=yellow`); a static check that every mapped box is painted to its outline. The pinned extract has one in Belfast: way 623116761 at (54.6004, -5.9357), in `full` only (found 14 Dec 2026, after T-410) | sonnet | high | any | T-410 | A test build around way 623116761 paints it to its outline with 0 findings; the slice and city_south cuts are byte-identical; no static check count is worse on the Slice |
| I-010 | todo | T-410's lane lines fail its own check in the city centre (low priority until a larger area is built): on the 2048 m test build `H:\BelfastData\mapng\i009\belfast_i009_box.zip` (cut `full`, centre 54.6004, -5.9357) `--only lanemarks` gives 42 findings, the same with or without the I-009 box: 23 `lane-line-wrong-side` (bus lines tagged left sit only 0.21 to 0.26 m left of the way), 16 `lane-line-gap` (up to 43 m with no junction near), 2 `lane-line-short` (ways 1217073301 and 596051800: about 11 m drawn of 80 m and 57 m tagged), 1 `lane-line-missing` (advisory cycle lane, way 627199671). For each kind find whether the paint or the check is wrong, and fix that one | sonnet | high | any | T-410 | `--only lanemarks` gives 0 findings on that test build and on city_south; the Slice build is unchanged |

### M0: Foundations

Outcome: Claude can run the game and the local model, safely and unattended.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-001 | done | Answer the decisions in section 4, or say "use the defaults" | you | - | you | - | Section 4 updated |
| T-002 | done | Connect this folder to `Cubewood/BeamNG-Belfast`. Create the `dev` branch, `.gitignore` (data, builds, images, secrets), `CLAUDE.md` under 200 lines (project rules, the rules in the game's `NOTE_FOR_MODDERS.md`, section 8 below) and `CREDITS.md` | sonnet | medium | any | T-001 | `dev` exists, `git status` is clean, nothing over 5 MB is tracked |
| T-003 | done | Write `tools/bootstrap.ps1`: Node 22, GitHub CLI, Python 3.12 through uv, geospatial libraries, with uv and npm caches on H: | haiku | medium | any | T-002 | Runs twice cleanly and prints all versions |
| T-004 | done | Guard rails: deny rules and `PreToolUse` hooks that block writes to the Steam game folder, pushes to `main`, committing secrets and any use of `-mcpremote` | sonnet | high | any | T-002 | A test shows each rule blocking |
| T-005 | done | Prove BeamNG's built-in MCP live: launch windowed with `-userpath H:\BeamNG-QA\profile -enablemcp`, then call `initialize`, `tools/list`, `get_status` and `screenshot_image`. Record whether the window steals focus and how background frame limiting behaves. Confirm MCP stays off in your normal profile | sonnet | medium | game | T-003 | `docs/spikes/mcp.md` holds the real tool list and results. Your normal profile is unchanged |
| T-006 | done | `tools/gamectl.py`: lock file, launch, wait until ready, load level, stop, QA settings (1280x720, audio off, background frame limit off, telemetry off). It may only kill the process it started, and must exit at once if BeamNG is already running | sonnet | high | game | T-005 | Three unattended start and stop cycles pass |
| T-007 | done | `tools/vlm.py`: start the LM Studio server, load Qwen, send an image with a JSON schema, unload. Record `lms load --estimate-only`, video memory and seconds per frame at low and medium reasoning | sonnet | medium | gpu | T-003 | 20 frames return valid JSON. Video memory returns to baseline after unload |
| T-008 | done | Load the game and Qwen together at 1280x720 on low settings. Decide whether a closed-loop local play-test is workable | sonnet | medium | game | T-006, T-007 | Verdict with numbers in `docs/spikes/gpu.md` |
| T-009 | done | `tools/next_task.py <day or night>` prints only the next ready row. `tools/task_state.py` sets a status | sonnet | medium | any | T-002 | Unit tests pass against this file |
| T-010 | done | Loop kit: `.claude/agents/` pinned per model and effort (`builder`, `builder-light`, `architect`, `architect-deep`, `steward`) and project commands `/next-task`, `/qa`, `/triage`, `/truth`, `/vr-review`, `/status` (note: dry runs were manual walk-throughs in a throwaway repo; first real slash-command run still to be confirmed in a new session) | sonnet | high | any | T-004, T-009 | Each command completes a dry run on a dummy task |
| T-011 | todo | Approve the schedules in GUIDE.md section 5 and let Claude create them (note: deferred by you on 10 Nov 2026; unattended running is on hold because of usage limits) | you | - | you | T-010 | Schedules appear in the app |

### M1: First drivable Belfast

Outcome: you have driven a real slice of Belfast and we know what is wrong with it.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-101 | done | Review MapNG commit `d605117` before running any of it: network calls, telemetry, bundled data licences, and how it handles UK rules today | opus | medium | any | T-002 | `docs/spikes/mapng.md` ends in go or no-go |
| T-102 | done | Add MapNG as a pinned submodule in `third_party/mapng`, run its unit tests, and wrap `scripts/sweep/exportArea.mjs` in `tools/mapng_export.py` | sonnet | medium | any | T-101, T-003 | Unit tests pass and a sample area exports |
| T-103 | done | Generate `belfast_slice`: a 2048 m square at 1 m per pixel around your test centre, using stock OSM and free elevation, without satellite imagery | sonnet | medium | any | T-102 | Level linter reports 0 errors. Zip installed in the QA profile only |
| T-104 | done | Run MapNG's `runIngameTests` and `driveTest --no-street` on the slice | sonnet | medium | game | T-103, T-006 | Results saved, summary in `docs/spikes/baseline.md` |
| T-105 | todo | Ask Claude to deploy the slice to your normal mods folder, drive it in VR for 15 minutes, and write notes using the template in GUIDE.md section 4 (note: deferred by you on 13 Nov 2026 until the map is further along) | you | - | you | T-103 | Notes in `feedback/` |
| T-106 | done | Write the gap report. Decide whether MapNG stays as the generator with patches (expected) or parts need replacing. Re-rank M3 and M4 to match (note: on 13 Nov 2026 you deferred the VR drive, so this runs on the automated findings only; revisit after T-105) | opus | high | any | T-104 | `docs/decisions/001-generator.md` written, this file updated |

### M2: Belfast data

Outcome: official heights and widths, and a pinned, repeatable set of inputs.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-201 | done | `config/aoi.yaml`: Slice, City South and Full squares, coordinate systems, and lat/lon to game-world transforms | sonnet | high | any | T-106 | Round-trip tests accurate to under 1 cm |
| T-202 | done | Pinned OSM: download the Geofabrik extract for Ireland and Northern Ireland, cut the map area, record hash and date | sonnet | medium | any | T-201 | Rebuild is byte-identical. No Overpass calls in the build |
| T-203 | done | Elevation: download the four Belfast City LiDAR zones (about 1.4 GB), mosaic them, check coverage, fill gaps from the OSNI 10 m model, resample to the level grid and write MapNG's height file (note from T-106: write it as `gpxz.f32` with `gpxzSmooth: false` and give `tools/mapng_export.py` a DEM option, or MapNG adds synthetic relief) | sonnet | high | any | T-201 | Coverage map shows no gaps inside the map area |
| T-204 | todo | Elevation check: compare 2006 LiDAR with newer sources along roads. Flag where the city has changed, using the 2012 York Street LiDAR where useful | sonnet | high | any | T-203 | Changed areas listed, each with a chosen handling |
| T-205 | done | Ingest DfI Highway Network and Carriageway Details, match them to OSM ways, and output width per way with a confidence score | sonnet | high | any | T-202 | Coverage report for the map area, with a hand-checked sample of 30 ways |
| T-206 | done | Ingest DfI Controlled Pedestrian Crossings and compare with OSM signals and crossings | haiku | medium | any | T-202 | Mismatch list written |
| T-207 | done | Overrides system: file schema, apply step, conflict detection when OSM changes, tests | sonnet | high | any | T-202 | Tests pass, including a changed-way conflict |
| T-208 | done | Generate `CREDITS.md` and in-level credits from a source manifest: OSM (ODbL), Open Government Licence statements, the Cyient Europe note the LiDAR requires, MapNG | haiku | medium | any | T-203 | Every data source has an attribution line |

### M3: Automatic QA

Outcome: every night, a build is tested without you or Claude, and you get a short digest.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-301 | done | Static checks: MapNG's linter plus connection, one-way, height and budget checks against the pinned data (note: T-106 re-ranked this first: start on the current slice export without T-202; add OSM buildings reaching into the driving lanes by area, terrain steps across drivable lanes, and missing stock assets via a game file index; see `docs/decisions/001-generator.md` gaps 1, 2, 14) | sonnet | high | any | T-103 | Planted faults are all caught |
| T-302 | done | Route drive suite: adapt MapNG's `driveTest` to named routes around the test centre, with per-frame telemetry | sonnet | high | game | T-104 | Runs unattended and writes metrics JSON |
| T-303 | done | Junction camera sweep: driver's-eye view from the right-hand seat at 30 m and 10 m before every route junction, at fixed lighting | sonnet | medium | game | T-302 | JPG and pose file for each junction approach |
| T-304 | done | Image judge: close the game, load Qwen, judge frames against a JSON schema, unload | sonnet | high | gpu | T-303, T-007 | Each frame gets defect type, confidence and reason |
| T-305 | done | Build a labelled evaluation set of at least 150 frames, half with planted faults. Label with Claude vision, and you spot-check the disagreements | sonnet | high | any | T-303 | Set saved in `qa/eval/` |
| T-306 | done | Measure Qwen on the evaluation set. Write a trust table per defect type. Fault types under 90% precision go to Sonnet or are dropped | sonnet | medium | gpu | T-304, T-305 | `docs/spikes/vlm-eval.md` with thresholds |
| T-307 | done | Digest and issue cards: `DIGEST.md` under 60 lines, plus `issues/Q-*.md` with location, metric and image path, de-duplicated between runs | sonnet | medium | any | T-302 | A rerun creates no duplicate cards |
| T-308 | done | Flag-this-spot key: a dev-only extension that logs position, heading, speed and a screenshot when you press a bound key or wheel button in VR | sonnet | medium | game | T-006 | A test flag produces a complete record |
| T-309 | done | `qa/run_qa.ps1`, started by hand in a session (or `/qa`): build, G0 to G4, digest, clean shutdown. Rescoped 9 Dec 2026 from a 01:00 Task Scheduler nightly (note: 9 Dec 2026: first run started by hand, 2026-12-09_210550, exit 0; G0 fail on the known baseline (53 high), G1, G2, G3 (10 of 10), G4 pass; nothing left running) | sonnet | high | game | T-301, T-304, T-307 | A complete run started by hand leaves nothing running |
| T-310 | done | Regression gate: compare each QA run with the last accepted metrics and block release candidates that get worse (note: 13 Dec 2026: qa/regress.py compare/accept/show; accepted metrics seeded from run 2026-12-09_210550 in qa/accepted/belfast_slice.json; regress stage in run_qa.ps1 writes summary.json regression and DIGEST.md; tests/qa/test_regress.py plants 9 regressions, all blocked (exit 10); real run vs seed passes; full run not yet seen with the stage (dry run only)) | sonnet | medium | any | T-309 | A planted regression is blocked |
| T-311 | done | Drive suite accuracy (from T-106, `docs/decisions/001-generator.md` gaps 3 and 4): slow to a learner's speed over mapped traffic calming (or exempt it from the bump limit), and judge lane side against the lane the car is in, not the way centreline, on roads with unequal lanes such as Hospital Road `lanes=4` | sonnet | medium | game | T-302 | A rerun logs no bump event at mapped traffic calming, and no wrong-side samples that the lane layout explains |

### M4: UK road correctness

Outcome: roads read like Belfast roads, and the Slice passes G0 to G4.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-412 | done | MapNG patch (first on the `belfast` branch, set it up as T-403 describes): cut OSM buildings back from the driving lanes by overlap area or depth, not by share of the footprint (`services/buildingRoadConflicts.js:232` keeps building 1260690275 in the lane at (-211, -93)), and list what stays. From T-106, `docs/decisions/001-generator.md` gap 1 (note: closed 13 Nov 2026 with one finding accepted by you: OSM building 1259387657, `building=construction`, has service roads mapped through it at (76, -116); it is an OSM data issue on a non-navigation road, see `docs/mapng_patches.md`) | sonnet | high | any | T-301 | Upstream tests pass, a new test covers a large footprint with a small lane overlap, and the T-301 check reports no OSM building in the lanes on the Slice |
| T-413 | blocked | MapNG patch: blend the graded corridors of meeting roads across their full width at junction mouths (26 to 28 cm step on Hospital Road at Newtownbreda Road, (199, 284); MapNG's joint check only compares centreline ends, `services/structures/metrics.js:105-144`). From T-106, gap 2 (note: Patch 0005 merged: in-lane step at (199,285) gone, junction-mouth steps 136 to 41. Step check still fails (403, mostly kerbs at lane edges); drive suite 8 of 10, new crashes at (141,276) and (-194,-146). Needs a decision on the step check and a look at the two crashes) (note: Patch 0005 merged: in-lane step at (199,285) gone. Step check now counts in-lane stencils only: 100 left, 23 on navigation roads, worst 0.61 m on Milltown Road at (-39,333). Drive suite 8 of 10, new crashes at (141,276) and (-194,-146). Next: parallel carriageways (Milltown Road) and the two crashes) | opus | xhigh | game | T-412 | Upstream tests pass, the T-301 step check finds no step over 0.15 m across drivable lanes off bridges, and the drive suite has no crash at (-211, -93) or (194, 284) |
| T-407 | blocked | Left-hand traffic and AI: `rightHandDrive: true`, UK light sequence (red, red and amber, green, amber), one-ways, turn restrictions (note: T-106 moved this up and dropped T-403: `rightHandDrive` is set and AI keeps left on two roads (I-001); still to check are roundabouts, one-ways, turn restrictions and signals, none of which needs UK markings) (note: 15 Nov: keeps left, clockwise on the C302 roundabout, 0 wrong-way one-way samples, all 28 heads in UK order; six always-red heads fixed in the export (pipeline/signals_fix.py), t407 build 10 of 10. Not met: one car ran a red 25 m after another light, a game AI limit (ai.lua:4830). Needs your decision to accept) | sonnet | high | game | T-302 | AI keeps left and obeys signals on all routes |
| T-401 | done | `rules/uk_markings.yaml` from the Traffic Signs Manual. Check Northern Ireland's own regulations against the GB values, and add zebra and zig-zag rules | sonnet | high | any | T-106 | Every rule cites its diagram and source |
| T-402 | done | UK decal materials made by us: centre, lane and warning line patterns, give-way, double yellow, zig-zag and box junction | sonnet | high | any | T-401 | Materials load with no missing textures |
| T-403 | done | Apply UK markings inside MapNG with the smallest possible patch, kept on a `belfast` branch | opus | xhigh | any | T-102, T-402 | Upstream tests pass, and new tests cover each UK pattern |
| T-404 | done | Junctions: give-way and stop line placement, kerb radii, roundabouts, mini-roundabouts and signalled junction layout (note: T-106: the Slice's OSM has no mini-roundabouts or box junctions, so do give-way lines, stop lines and the two roundabouts first) (note: 18 Nov: MapNG patches 0008 (UK junctions: Give Way lines at every minor mouth, 154 on the Slice, was 35; roundabout 1003.1 on 6 of 6 entries; Creating Places kerb radii 6 m / 10 m) and 0009 (road snapping keeps shared junction nodes) merged to dev. Build t404 passes G3, 10 of 10 (run 2026-11-18_133155), and is now in the QA profile. Static gate fails on kerb-radius-small only: 20 of 226 corners under 4 m, where a house near the corner splits the sidewalk and the short kerb-only piece gets its own 1.5 to 3 m return (MapNG sidewalk joinCorners). New kerb-height finding at the 0.20 m limit on Woodland Manor (958,588). Signals measured, not changed: 3 of 28 stop points inside the crossing carriageway, 23 of 24 primary heads under 1.5 m past the line. Needs your decision: accept the 20 corners, or a second opus xhigh pass on the sidewalk code. Details in docs/junctions.md) (note: 18 Nov: accepted by you: the 20 short kerb returns under 4 m are a known residual, not a failure of T-404) | opus | xhigh | any | T-403 | Static geometry tests pass, and G3 passes on the Slice |
| T-405 | done | Spike: do osm2streets (Apache-2.0) lane and junction polygons improve complex junctions enough to justify adding them? (note: 14 Dec 2026: verdict No (docs/spikes/osm2streets.md). Five junctions on the t409 Slice against osm2streets fc119c47 on the same pinned OSM: fed DfI widths it paves 69 to 87% of MapNG's kerb-bounded junction paving (corner splays and carriageway splits left bare, no kerb returns), splits Hospital Road / Milltown Road into 19 pieces, infers no Give Way line and drew 7 stop lines for 20 signal nodes; widths match only when DfI is fed as width tags. One gain, a planar layout with no decal overlap, has no known defect behind it. MapNG stays (decision 001)) | opus | medium | any | T-404 | Written verdict with five before-and-after junctions |
| T-406 | done | Road widths: DfI where matched, then OSM tags, then class defaults for NI (note: 15 Nov: on branch loop/T-406 (commit 6ae1bb1), NOT merged to dev. Widths check: 8 of 158 comparable DfI ways within 0.75 m on i007, 141 of 158 (94% by length) on the t406 build. Left: 5 high or medium confidence ways (A55 Belvoir Road x4, Milltown Road x1) need a MapNG patch (same-name ways merge into one road at the first way's width; add width to getDecalMergeStyleKey), 12 low-confidence ways not fed, one 17.8 m way over the class clamp. Drive suite 2026-11-15_183606 on t406 fails G3: 4 of 10; six routes no longer match the graph (rebuild routes), and the driven ones show new scrapes at (-129,129), (-133,131), (-296,-161), a bump of 8.0 at (7,294) and 28 to 106 wrong-side samples. Find out whether those are real or the judge using old lane widths before merging) (note: 15 Nov, second pass, branch loop/T-406 at 3a6e92a, still NOT merged: causes found and fixed for the refused routes (a 14.3 m one-lane AI road joined the two Hospital Road carriageways; wide carriageways now keep the lanes' driving width plus a shoulder strip), the pole crash at (127,275) and the Haddo Woods kerb strike; the wrong-side counts were stale route lines. Final build t406d: widths 140 of 158, steps 90, kerbs 0, suite 2026-11-15_223352 9 of 10, G3 fail: lady-ishbel-loop-reverse crashed at (-130,129) (passed on a rerun, bump 11.1 at the known drop against 6.1 on i007; the West link went from 10.6 m to 6 m). Routes on that branch match t406 builds only; dev's routes copy is H:/BelfastData/mapng/t406b/routes_dev_i007.json. Next: opus, with the MapNG vertical-curve and merge-key patches) (note: 15 Nov, opus pass, branch loop/T-406, still NOT merged: MapNG patches 0008 (junction-mouth cores at least 6.5 m), 0009 (round a sharp bend at a T vertex; replaces one upstream test) and 0010 (kerb ends stop a corner radius back) are on the branch only. Build t406e, suite 2026-11-15_234431: 10 of 10 completed, G3 fail on one bump of 8.3 at the Lady Ishbel drop (-193,-145) (i007: 6.1; limit 7); the (-130,129) kerb strike is gone; kerb scrapes at Haddo Woods and the roundabout remain; new console error 'Hook discarded: FilteredInputChanged' unexplained. Widths 140 of 158, steps 85 (18 on navigation roads), kerbs 0. The merge-key patch was not made. Next: ease Lady Ishbel's own profile (15% to 8.5% at one node) in profileSolve.js, opus xhigh; and rule whether kerb scrapes count against the gate) (note: 18 Nov, opus xhigh pass after rebasing onto dev (patches renumbered 0010 to 0012; 0012 reads UK_CORNER_RADII), branch loop/T-406 at f6bb6a0, NOT merged, not pushed. New MapNG patches 0013 (a side road leaving a junction starts at the through road's cross grade and steepens 0.01 per m; Lady Ishbel leaves Hospital Road at 2.3%, was 9.4% then 15%) and 0014 (width and mapng:carriageway_max in getDecalMergeStyleKey). Build t406f (0001 to 0014): Done-when met, widths 145 of 158 (high 77/77, medium 57/57; the 13 misses are low-confidence matches not fed); steps 78 (t404 98), kerbs 1, signals 0. Drive gate: 2026-11-18_183125 9 of 10 (haddo-woods-loop crash on a 0.13 m kerb at (-297,-159): the AI leaves a 12 m right bend 0.45 m wide of its lane on a 6.0 m class-default street), 2026-11-18_184913 10 of 10 G3 pass; Lady Ishbel bump 6.1 (was 8.3); worst bump 6.8 at (-54,340) on Milltown Road, new with 0014; console clean. Junction gate regresses against dev: 1 roundabout entry unmarked (450,872), 4 junction-line-on-priority-road, 1 junction-mouth-unmarked, 1 junction-line-no-mouth (from the widths under T-404's lines; present with 0001 to 0012 alone). A 0.3 m channel inside 6 m streets (t406g) broke kerbs (91) and steps (150) and was reverted. QA profile holds t404 again. Next needs you: how to keep the AI off kerbs on 6 m streets (AI kerb margin in MapNG, wider class default where DfI has no match, or slower suite), and whether to go to Fable) (note: 18 Nov, second opus xhigh pass (you chose an AI kerb margin): merged to dev. Patches 0015 (the AI path of a two-way kerbed street with under 0.5 m beside its lanes sits 0.5 m inside each kerb, at least 4.5 m wide; only the _ai roads change), 0016 (a T vertex stays where a public side road goes straight on), 0017 (a P-shaped loop is split at its own node); one-way ways with no DfI or OSM width keep MapNG's lane width. Build t406i (0001 to 0017): widths 145 of 158 (high 77/77, medium 57/57), drive gate 2026-11-18_211606 and 2026-11-18_212543 both 10 of 10, G3 pass, 0 scrapes, worst bump 6.1, console clean. Junction gate: kerb-radius-small 4 (accepted kind) and one junction-mouth-unmarked at Old Milltown Road (-771,613) that is the check's 3.0 m on-the-priority-road tolerance on a 12.2 m arm (line middle about 3.05 m out), not the map. Kerb check 82 and steps 150 because the checks now measure 0.5 m nearer the kerbs on the 348 streets with an _ai road (79 of 82 kerb and all 41 high step findings are on _ai roads); not a change in the ground. Milltown Road dip at (-42 to -53, 332 to 340) left, bumps 5.5) | sonnet | high | any | T-205, T-403 | G0 width target is met where DfI data exists |
| T-408 | done | Speed limits: mph throughout, with NI defaults where `maxspeed` is missing | sonnet | medium | any | T-202 | Every road edge has a limit |
| T-409 | done | UK road signs from the Department for Transport sign images (Crown copyright, reproducible if accurate and not misleading), placed from OSM rules (note: 13 Dec 2026: merged to dev. MapNG patch 0018 + pipeline/uk_signs.py: DfT gov.uk faces (fetched at build, sha256 pinned, not in git) on our own _cubewood plates and posts, sized from TSM 3/4; rules/uk_signs.yaml. Faces the driver: static check kind signs, 0 findings on 272 plates. Readable at 20 m: Qwen named 19 of 22 in-game frames whole (1280x720, FOV 55), 22 of 22 cropped; misses roundabout 510 x2 and road humps 557.1 x1, faces correct but 22 to 30 px wide. You decide: accept, or judge in VR. QA run 2026-12-13_194300 on loop/T-409: G1 to G4 pass, G3 10 of 10, regression pass. Dropped: chevrons 515 (no DfT image), priority_road, limits over 60. NI 1997 diagram numbers unverified) (note: 13 Dec 2026: you accepted the readability result (19 of 22 whole frame, 22 of 22 cropped) as done) | sonnet | high | any | T-403 | Signs face the driver and are readable at 20 m |
| T-410 | done | Bus lanes, cycle lanes, yellow boxes and kerbside lines from OSM tags (note: T-106: none are tagged in the Slice; lowest priority until a larger area is built) | sonnet | medium | any | T-403 | Static checks match the tagged lengths |
| T-411 | todo | Fix the Slice until it passes G0 to G4 | sonnet | high | game | T-404, T-406, T-407, T-408, T-409, T-309, T-311, T-413 | Three consecutive QA run passes |

### M4b: Belfast character

Outcome: the map feels like Belfast, not any British town. Roads come first, so this starts after the Slice passes G0 to G4 (T-411), apart from the licence work. Survey: `docs/asset-survey.md`. Third-party assets live in `H:\BelfastData\assets\`; git holds only the manifest and credits.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-414 | done | Asset licence register: check each candidate in `docs/asset-survey.md` on its own page (Kenney, Quaternius, KayKit, Poly Haven, ambientCG, Commons flags, BlendSwap signs), and first look in the game's own `content` for stock items we can reuse (bollards, lamp posts, fences, flags). Write `data/assets/manifest.json` (source URL, author, licence, hash) and CREDITS lines | sonnet | medium | any | T-208 | Every asset in the manifest is CC0 or CC-BY with a credit line, none is NC or ND, and no asset file is tracked in git |
| T-415 | done | Decide content policy: real murals or our own originals, whether any political or paramilitary imagery appears (recommended: none), and flag density by zone | you | - | you | T-414 | Decision recorded in section 4 |
| T-416 | todo | Flags: draw Union Flag, Ulster Banner and Irish tricolour textures, plus each paramilitary flag the photos show flown, a flag and bunting prop with a cloth-like material, and a zone file (`data/overrides/` style, evidence per zone) giving Union Flags and Ulster Banners in loyalist areas, tricolours in nationalist areas and sparse flags elsewhere, with zones drawn by community, not by compass (decision 8: the Shankill is loyalist, the Short Strand nationalist). Paramilitary flags (UVF, UDA, IRA and similar) go only where a photo shows them flown, each place with its evidence. Place on lamp posts, house fronts and bunting lines | sonnet | high | game | T-411, T-414, T-415 | Props load with a clean console, density per zone matches the zone file, and flags are readable at 30 m |
| T-417 | todo | Street furniture beyond signs: pillar box, bollards, lamp posts, bus shelters and railings, from CC0 or our own simple meshes, placed from OSM nodes where tagged | sonnet | high | game | T-409, T-414 | Each prop loads with a clean console and sits on the pavement, not in the lane |
| T-418 | todo | House look: red-brick terraces, pebbledash and render semis, and Belfast roof and chimney shapes, with CC0 brick and render textures on MapNG's building generation. Keep it cheap, since buildings only need to look like a city | sonnet | high | game | T-412, T-414, T-702 | Three street types look right in a frame set, and building draw cost stays within the T-701 budget |
| T-419 | todo | Murals: the real Belfast murals on their real walls, political and paramilitary ones included (decision 8), as decal materials made from photos (your own first, then Mapillary or Commons, never Google). A mural list in git names each mural's wall position, photo source and author, but holds no picture; the pictures stay in `H:\BelfastData\murals\` | sonnet | medium | game | T-415, T-418 | Each listed mural shows on its real wall in a frame set, every list entry names its evidence, and no mural picture is tracked in git |
| T-420 | todo | Landmarks that fall inside the built area, as low-poly stand-ins: Samson and Goliath cranes, Titanic Belfast, City Hall, Harland and Wolff and others. Not needed for the Slice, which only covers Hydebank | sonnet | high | game | T-704, T-414 | Each landmark is recognisable from the road at distance and stays within budget |

### M5: Street truth

Outcome: differences from the real street get found and fixed with evidence.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-501 | todo | Create a Mapillary account and developer token. Save it in `%USERPROFILE%\.config\belfast\secrets.env` | you | - | you | - | Token saved outside the repo |
| T-502 | todo | Mapillary coverage report for the map area and routes | haiku | medium | any | T-501, T-201 | Percentage of route junctions with photos from 2020 or later |
| T-503 | todo | Truth fetch: run MapNG's `streetCompare --source mapillary`, keeping images out of git, and pair each with a game frame at the same place and heading | sonnet | medium | game | T-502, T-303 | Image pairs produced for route junctions |
| T-504 | todo | Comparison prompt and schema for lanes, control type and markings, measured on 30 hand-checked pairs | sonnet | high | gpu | T-503, T-306 | Accuracy recorded per field |
| T-505 | todo | Correction policy: what can be auto-applied, what needs Claude and what needs you | opus | medium | any | T-504 | `docs/decisions/002-corrections.md` written |
| T-506 | todo | Fix proposer: turn confirmed differences into override entries with evidence links | sonnet | high | any | T-207, T-505 | A proposed fix applies, and the rebuilt junction scores better |
| T-507 | todo | Re-check only the changed junctions after each fix | sonnet | medium | game | T-506 | Single-junction loop completes in under 10 minutes |
| T-508 | todo | Optional: with your instructor's agreement, record a mounted dashcam on lessons. Your own footage is the best evidence for your routes | you | - | you | - | Footage saved in `H:\BelfastData\dashcam` |

### M6: Test practice

Outcome: the map works as a practice tool.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-601 | todo | Learner car: Covet `15le_M` as the level's default vehicle, plus our own L-plate part | sonnet | medium | game | T-411 | Spawns at the driver's seat on the right |
| T-602 | todo | Spawn points at the test centre and around the map | haiku | medium | any | T-411 | Each spawn starts on the road, facing the right way |
| T-603 | todo | Ask your instructor which areas tests tend to use, and note them | you | - | you | - | Notes in `feedback/` |
| T-604 | todo | Six to ten practice routes around the test centre | sonnet | high | game | T-603, T-411 | All routes pass G3 |
| T-605 | todo | Manoeuvre spots: reverse around a corner, turn in the road, reverse park on road and in a bay, emergency stop. Confirm kerbs exist and collide at each | sonnet | high | game | T-604 | Each spot has a spawn and a probe check |
| T-606 | todo | Design practice mode: independent driving following signs or a series of directions, plus faults the game can actually measure (speeding, stop-line overrun, wrong way, kerb strike, stalls) | opus | medium | any | T-604 | `docs/decisions/003-practice-mode.md` written |
| T-607 | todo | Build practice mode as a UI app in mph, with route prompts and a fault log | sonnet | high | game | T-606 | A full route runs and the log is correct |
| T-608 | todo | Traffic and parked cars, tuned for left-hand driving on residential streets | sonnet | medium | game | T-407 | Ten-minute soak with no crashes |
| T-609 | todo | VR pass: comfort, seat position and UI placement | you | - | you | T-607 | G6 passed on the Slice |

### M7: Scale and performance

Outcome: as much of Belfast as VR can carry.

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-701 | todo | Limits test on 0.40.4: 4096 and 8192 px terrain, DecalRoad count, static object count, AI road graph size, load time | opus | high | game | T-411 | `docs/spikes/limits.md` with safe budgets |
| T-702 | todo | Building strategy: more detail along routes, merged and simple elsewhere | sonnet | high | any | T-701 | Counts within the budget |
| T-703 | todo | Frame-time proxy for VR: fixed route at headset-like resolution, logging CPU and GPU time and draw calls | sonnet | medium | game | T-701 | Repeatable within 5% across two runs |
| T-704 | todo | Grow to City South (4 km) | sonnet | high | game | T-702, T-703 | G0 to G5 pass, G6 by you |
| T-705 | todo | Grow to Full (8 km), if T-701 allows | opus | high | game | T-704 | G0 to G5 pass, G6 by you |
| T-706 | todo | After each BeamNG update, rerun the smoke suite and report what changed | haiku | medium | game | T-309 | Report in `reports/` |

### M8: Release and extras

| ID | Status | Task | Model | Effort | Where | Needs | Done when |
|---|---|---|---|---|---|---|---|
| T-801 | todo | Private release packager producing `belfast_cubewood.zip` under BeamNG's naming rules, and a deploy script | haiku | medium | any | T-411 | The zip loads with only this mod enabled |
| T-802 | todo | Public release checklist, only if decision 5 changes: no third-party imagery, full credits, ODbL obligations, BeamNG repository rules | sonnet | medium | any | T-801 | Checklist complete and approved by you |
| T-803 | done | Optional: review `llm-game-automation-mcp` at a pinned commit and build it from source | opus | high | any | T-001 | Written security review ends in go or no-go |
| T-804 | blocked | Optional: test it on a QA profile for real gamepad driving, if the review passes | sonnet | medium | game | T-803, T-006 | Report says what it adds beyond the built-in MCP |
| T-805 | todo | Optional: weekly exploratory play-test by Qwen through LM Studio's MCP support, limited to safe tools (note: T-008 found game and Qwen cannot run together; would have to be turn-based) | sonnet | medium | game | T-008, T-306 | One useful report that scripts had missed |

## 8. Guard rails

Every agent follows these. T-002 copies them into `CLAUDE.md`, and T-004 enforces the ones that can be enforced.

1. Never write inside `H:\SteamLibrary\steamapps\common\BeamNG.drive`. It is reference material only.
2. Tests never touch your normal BeamNG profile. A build reaches your real `mods` folder only when you ask.
3. One game process at a time. Exit at once if BeamNG is already running, because you may be playing.
4. Never pass `-mcpremote`. BeamNG's MCP server has no login, so anything on this PC can call it while it is running. Keep it on only during QA.
5. Never push to `main`. Pushing to `dev` needs decision 3.
6. The repository is public. Do not commit secrets, game files, Mapillary images or raw datasets.
7. No Google Maps content in any data, prompt or fix.
8. Every entry in `data/overrides/` names its evidence.
9. Only use Lua functions that exist in the game's `lua/` folder.
10. Nothing is done until it has run in the game with a clean console. Report failures as failures.
11. Read third-party code before running it, and pin it to a commit.

## 9. Risks

| Risk | Effect | Response |
|---|---|---|
| The built-in MCP is not in BeamNG's public docs and could change | QA stops after a game update | T-706 checks each update. EarthNG's file-based bridge is the fallback design |
| MapNG changes quickly and its export code is very large | Patches conflict | Pin a commit, keep patches small, offer general fixes upstream |
| 2006 LiDAR is out of date in places | Wrong heights on newer roads | T-204 finds these, and overrides handle them |
| 4 km or 8 km is too heavy for VR | Smaller map than hoped | Grow in steps with measured budgets |
| Qwen judges images badly | Noise in the digest | T-306 measures it first. Scripts remain the main gate |
| Mapillary coverage is thin | Fewer truth checks | T-502 measures it. Your own dashcam footage fills gaps |
| An unattended agent does something unwanted | Lost work or a broken branch | Guard rails, `dev` only, one task per run |
| Limited RAM (31 GB) and space on C: (67 GB free) | Crashes or a full disk | Run game and model in turn, keep data and caches on H: |

## 10. What has not been verified yet

- BeamNG's built-in MCP has now been run live (T-005, T-006). `load_level` and screenshots are proven on a stock level only.
- MapNG has not been run. Its headless export and tests were read as code only.
- Mapillary coverage of Belfast is unknown until you have a token.
- 8192 px terrain and all VR performance on 0.40.4 are unmeasured.
- Qwen's accuracy on BeamNG screenshots is unmeasured.
- The GB marking values have not been checked against Northern Ireland's own regulations (T-401).
- The Carriageway Details spreadsheet was not opened, and its download link redirects. Its description says it has widths and coordinates.
- Engine figures quoted from BeamNG.Earth were measured on 0.39.4.

## 11. Sources

- BeamNG, read directly from your install: `lua/ge/extensions/mcp/`, `lua/ge/client/parseArgs.lua`, `NOTE_FOR_MODDERS.md`
- [BeamNG level formats](https://documentation.beamng.com/modding/levels/level_formats/), [EULA](https://www.beamng.com/game/support/policies/eula/), [modding guidelines](https://beamng.com/game/support/policies/modding-guidelines/)
- [MapNG](https://github.com/nikkiluzader/mapng), [BeamNG.Earth](https://github.com/TecnaGamer/BeamNG.Earth), [EarthNG](https://github.com/Alezx311/earthng), [llm-game-automation-mcp](https://github.com/CorruptedAng3l/llm-game-automation-mcp), [osm2streets](https://github.com/a-b-street/osm2streets)
- [Maps Experience agent tools](https://developers.google.com/maps/ai/maps-experience-agent-tools), [Google Maps Platform Terms](https://cloud.google.com/maps-platform/terms)
- [Claude: choosing a model](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model), [models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- OpenDataNI: [LIDAR Belfast City 2006](https://www.opendatani.gov.uk/dataset/lidar-belfast-city-2006), [Highway Network](https://www.opendatani.gov.uk/dataset/highway-network), [Carriageway Details](https://www.opendatani.gov.uk/dataset/carriageway-details), [Controlled Pedestrian Crossings](https://www.opendatani.gov.uk/dataset/pedestrain-crossing)
- [nidirect test centres](https://www.nidirect.gov.uk/articles/driving-and-vehicle-test-centres), [about the practical test](https://www.nidirect.gov.uk/articles/about-practical-test-cars)
- [Mapillary terms](https://www.mapillary.com/terms), [OSM copyright](https://www.openstreetmap.org/copyright), [UK traffic sign images](https://www.gov.uk/guidance/traffic-sign-images)
- Road counts come from Overpass API queries on 8 November 2026, for the box 54.5432, -5.9935 to 54.6168, -5.8665
