# Spike: osm2streets junction and lane polygons against MapNG (T-405)

Date 14 December 2026. Question (task.md T-405): do osm2streets (Apache-2.0) lane and junction polygons improve complex
junctions enough to justify adding them? This is the gate that decision 001 names for replacing junction geometry
(`docs/decisions/001-generator.md`, "When to look at replacing a part again", item 1).

## Verdict

**No. Do not add osm2streets.** At all five junctions, its junction geometry is less complete than what MapNG already
builds. It brings nothing a UK learner map needs that MapNG lacks. Decision 001 stands: MapNG stays the generator, with no
replaced part.

- **It paves less of the junction.** Fed the same DfI widths as MapNG, osm2streets' road and junction polygons cover
  69 to 87% of the paving MapNG lays inside its own kerbs within 45 m of each junction. It leaves 189 to 1,104 m² per
  junction as bare ground: the corner splays, the wedges where carriageways split and join, and the space between
  slip roads. Its junction polygons have straight corners and no kerb return. MapNG has Creating Places radii of 6 m
  and 10 m (T-404).
- **It does not merge complex junctions.** Hospital Road / Milltown Road has 13 OSM junction nodes. osm2streets turns
  them into 19 junction polygons (22 with OSM's own widths), and the largest merges 4 nodes. Its dual carriageway
  experiment gives 23. MapNG's overlapping decals at least pave the junction box in one piece.
- **It has no UK junction markings.** It infers no Give Way line anywhere. It draws a stop line only at a signal node,
  and in these windows it drew 7 stop lines for 20 signal nodes, all of which carry a direction tag. MapNG has 33 Give Way, Stop and signal lines
  in the same windows (patch 0008). Only 3 of them have an osm2streets stop line within 5 m. Its other markings are
  A/B Street's own style, such as a direction arrow every 20 m on every lane, not TSRGD diagrams.
- **Its widths are no better.** Without width tags every lane is 3.0 m, so 2-lane arms are 6.0 m against DfI's 4.7 to
  8.6 m. Fed DfI widths as `width=*` tags, it matches DfI exactly, which MapNG already does (T-406). So widths are
  neutral, not a gain.
- **It has one real advantage.** It gives a clean planar layout (roads trimmed back, one polygon per junction piece).
  MapNG's road decals overlap by 423 to 1,204 m² per window. No defect from that overlap is known: G1 consoles are
  clean, G4 found nothing, and the drive gate passes. Whether it shows in a headset is for T-105.
- **Adding it would be costly.** It is 2D only, with no heights, so MapNG's road-height solver would still have to drape
  every polygon. It is Rust, so the build would need a Rust or WASM toolchain (here: 610 MB of Rust plus 300 MB of crates). BeamNG
  DecalRoads are strips along a line, so a junction polygon would need a new mesh type or a strip approximation. Patches 0008, 0009 and 0016
  would have to be rewritten against a different junction model. It also drops closed loops: the turning loop at
  Old Milltown Road is missing from its output.

**What would reopen this.** Either of two findings: T-105 (VR) finds the overlapping decals or the junction surfaces
visibly wrong, or a larger area (city centre, I-010) shows junction failures MapNG cannot be patched for. The
comparison below re-runs in under a minute (see "Re-run").

## What was run

| Thing | Version and source | Checked |
|---|---|---|
| osm2streets | commit `fc119c47` (2 Oct 2025, `main`), github.com/a-b-street/osm2streets, tar.gz 7.2 MB | sha256 `eca15248...` |
| Its git dependencies, at the commits its `Cargo.lock` pins | `geom` `9bb49fc` (49 KB), `osm-reader` `7892405` (12 KB), `Muv` `2404d40` (GitLab, 278 KB), `abstutil` from `abstreet` `ca1fb9a` (12 files, 50 KB) | archives, not git clones (the abstreet repository is 427 MB) |
| crates.io crates | the versions in osm2streets' own `Cargo.lock`, unchanged (only our driver added); 35 MB download, 14 MB index | `cargo fetch` with git fetches blocked |
| Rust | 1.100.1 stable, minimal profile, via `rustup-init.exe` 12.8 MB from static.rust-lang.org | sha256 matches the published `.sha256` |
| Driver | `docs/spikes/osm2streets/driver/` (40 lines): reads `.osm`, clips, runs the transformations, writes GeoJSON | built `--offline --release` |

Read before running (guard rail 11):
- The parts of osm2streets on the path we used: `streets_reader/src/lib.rs`, the transformations,
  `geometry/mod.rs`, `render/mod.rs`, `render/output.rs`, the stop line code in `split_ways.rs` and
  `render/lane_markings.rs`, and the JS binding, to copy its options.
- Every `build.rs` and every network or process call in osm2streets and the vendored git dependencies.
- The build scripts of the crates.io dependencies that are less common (`osmpbf` generates code from `.proto` files;
  `heapless` and `rustix` probe `rustc`).

Nothing on the path we used opens a network connection or runs a program. Everything sits under
`H:\BelfastData\spikes\t405` and nothing went on PATH. Deleting that folder (1.6 GB, most of it the toolchain, crates
and `driver\target`) removes all of it.

Input: the pinned Geofabrik extract (`data/sources/osm.json`, the same file the Slice is built from).
`extract_osm.py` cuts every `highway=*` way that touches the Slice box plus 100 m, with the tags of its nodes and the
turn restrictions among those ways: 949 ways, 6,091 nodes, 14 restrictions. `add_dfi_widths.py` writes a second copy
with `width=<DfI width>` on the 188 ways in the high and medium DfI tiers, the widths T-406 feeds MapNG. osm2streets
ran with `MapConfig::default()` (the web app's defaults: no inferred sidewalks) on a square clip 40 m larger than each
picture. Each input ran in two modes: `standard_for_clipped_areas` (std), and the dual carriageway experiment as the web app's
checkbox sets it up (dual). It found GB and left-hand driving by itself and took 0.1 s per junction.

"Before" is the t409 Slice build `H:\BelfastData\mapng\t409\belfast_slice.zip`. Its road decals are the same as
the T-410 and I-009 builds, so it is current `dev`. Patches 0001 to 0018 are in it.

## Measures

All are on a 0.25 m raster in MapNG's world coordinates, within 45 m of the junction centre ("zone").

- **MapNG paving**: the drivable body decals (`road_asphalt_2lane`, `m_dirt_road`) or terrain painted `asphalt`
  (`terrain.ter` layer map).
- **Kerb-bounded paving**: that paving cut along MapNG's kerb faces (the sidewalk Colmesh, as the kerb check reads
  them), keeping the pieces that hold an OSM junction node. This is the surface a car can reach from the junction
  without crossing a kerb.
- **osm2streets paving**: its junction polygons, plus its lane polygons of carriageway types (driving, parking,
  shoulder, cycle, bus).
- **Lines**: MapNG's `jm_stopline*` and `jm_giveway*` decals (not triangles), and osm2streets' `vehicle stop line`.
- **Widths**: one sample per DfI way (high or medium) where it crosses 30 m from the centre: the MapNG decal width
  there, the osm2streets carriageway width of the road carrying that way, and the DfI width.

There is no ground truth for kerb lines: the Slice's OSM has no `area:highway` carriageways (one bus stop) and no
traffic islands. So "covers X%" measures how the two differ, not which is right. The pictures show where they differ.

## Five junctions, before and after

Pictures: `H:\BelfastData\spikes\t405\final\dfi\<name>_pair.png`. MapNG is on the left and osm2streets with DfI
widths on the right; magenta marks MapNG's kerb-bounded paving that osm2streets leaves unpaved. Also in that folder:
`_after_dual.png` (dual mode) and `results.json`. The same set without DfI widths is in `final\osm\`. Figures are DfI
widths first, OSM widths in brackets.

| # | Junction | OSM junction nodes in zone | osm2streets junction polygons in zone (std / dual) | MapNG decal pieces, overlap | Kerb-bounded paving | osm2streets covers it | Left unpaved | Lines: MapNG / osm2streets / within 5 m |
|---|---|---|---|---|---|---|---|---|
| 1 | Hospital Road / Milltown Road, signals and slip roads, (38, 261) | 13 | 19 / 23 (22 / 23) | 35, 1,204 m² | 3,096 m² | 70% (62%) | 939 m² (1,180) | 9 / 0 (1) / 0 (1) |
| 2 | Milltown Road / Belvoir Road, signals, (-98, 386) | 5 | 10 / 12 | 15, 423 m² | 3,046 m² | 70% (67%) | 928 m² (1,018) | 7 / 2 / 1 |
| 3 | Hospital Road / Newtownbreda Road / Purdysburn Road, the fork, (175, 282) | 3 | 7 / 7 | 18, 472 m² | 1,481 m² | 87% (80%) | 189 m² (298) | 1 / 0 / 0 |
| 4 | C302 roundabout, Newtownbreda Road, (457, 876) | 6 | 7 / 7 | 33, 720 m² | 3,678 m² * | 70% (58%) | 1,104 m² (1,531) | 7 / 3 / 1 |
| 5 | Old Milltown Road / Belvoir Drive, signals, (-783, 595) | 9 | 15 / 15 | 49, 507 m² | 2,694 m² * | 69% (64%) | 846 m² (970) | 9 / 2 / 1 |

\* The roundabout has no kerbs, so its kerb-bounded paving includes asphalt-painted ground around the ring that is
not carriageway. Measured against MapNG's decals alone, osm2streets covers 88% there. At junction 5 the figure
includes a turning loop that osm2streets drops (closed ways are not supported: `streets_reader/src/lib.rs`, "Cul-de-sacs
aren't supported yet").

Widths at 30 m (DfI / MapNG / osm2streets without width tags): Hospital Road 7.1 / 7.1 / 3.0; Milltown Road
6.3 / 6.3 / 6.0, 7.3 / 7.3 / 6.0, 6.2 / 6.2 / 6.0, 4.7 / 4.7 / 6.0; Newtownbreda Road 7.9 / 7.9 / 6.0; Belvoir Road
8.6 / 8.6 / 6.0; Old Milltown Road 5.7 / 6.0 / 6.0. With DfI `width` tags osm2streets gives the DfI figure on every
sampled way. The two dual carriageway arms (Hospital Road 10.5 m, Belvoir Road 11.0 m) have no single osm2streets road
to measure.

What the pictures show, junction by junction:

1. **Hospital Road / Milltown Road.** MapNG paves the junction box with overlapping strips plus asphalt-painted
   terrain, inside kerb returns. osm2streets cuts it into many small polygons, some of them slivers. It leaves the
   space between the slip roads and the main carriageways, and every corner splay, unpaved. 8 signal nodes, all with
   a direction tag, give no stop line with DfI widths, and 1 with OSM widths.
2. **Milltown Road / Belvoir Road.** The same pattern. osm2streets also leaves a gap between Milltown Road's two
   parallel carriageways, where MapNG paves across.
3. **The Hospital Road fork.** The closest match (87%). osm2streets makes one fork polygon where the carriageways
   meet. MapNG's 3-lane to 1-lane fork, the I-005 and I-007 site, is paved by overlapping decals and is already
   fixed for the AI.
4. **C302 roundabout.** Both have a ring of the same width. osm2streets gives 6 small fork polygons at the entries
   and no flare at any entry. MapNG paints the ground around the ring as asphalt (no kerbs here) and has 1003.1
   lines on every entry. osm2streets has none.
5. **Old Milltown Road / Belvoir Drive.** osm2streets' side-road mouths are square, with no splay. The two signal stop
   lines MapNG places inside the crossing carriageway (T-404's `signal-line-in-junction`, -0.26 and -1.49 m, at
   (-782, 572) and (-778, 573)) get no osm2streets stop line at all: its nearest are 15.8 and 19.9 m away. Of its 2
   stop lines here, one is 3.3 m from MapNG's line on the same approach.

## Not verified

- No game run. Nothing in the level changed, and the "after" is a geometry output, not a build. How either surface looks
  at driving height is T-105's question.
- No ground truth for kerb lines or islands (above). The real Hospital Road and Milltown Road junctions may have islands
  or hatching where MapNG paves. That would make MapNG's junction box too full, but osm2streets' gaps would not be
  islands either. They would be bare ground.
- Five junctions, two transformation sets, `inferred_sidewalks` off. With sidewalks inferred, osm2streets' junction
  polygons grow by the sidewalk width but stay one asphalt surface (`calculate_surfaces`: "TODO dissect the area").
- One run per setting. Repeated runs of the script on the same input gave the same counts and areas.

## Re-run

From the repository root, with the toolchain and sources under `H:\BelfastData\spikes\t405` as above (Rust env:
`RUSTUP_HOME` and `CARGO_HOME` under `...\t405\rust`; the driver's `Cargo.toml` expects `..\src\` and `..\vendor\`
beside it, so copy `driver\` to `H:\BelfastData\spikes\t405\driver` before building):

```text
set P=uv run --no-project --python 3.12
%P% --with osmium python -I docs/spikes/osm2streets/extract_osm.py H:\BelfastData\osm\ireland-and-northern-ireland-latest.osm.pbf H:\BelfastData\mapng\t409\belfast_slice.zip H:\BelfastData\spikes\t405\in\slice_highways.osm
%P% python -I docs/spikes/osm2streets/add_dfi_widths.py H:\BelfastData\spikes\t405\in\slice_highways.osm H:\BelfastData\dfi\widths_slice.json H:\BelfastData\spikes\t405\in\slice_highways_dfi.osm
cargo build --release --offline        (in H:\BelfastData\spikes\t405\driver)
%P% --with numpy --with shapely --with pillow --with scipy python -I docs/spikes/osm2streets/compare.py H:\BelfastData\mapng\t409\belfast_slice.zip H:\BelfastData\spikes\t405\in\slice_highways_dfi.osm H:\BelfastData\spikes\t405\driver\target\release\o2s_driver.exe H:\BelfastData\spikes\t405\final\dfi
```

Licences, if this is ever reopened: osm2streets Apache-2.0; `muv-osm` MPL-2.0; `country-boundaries` carries ODbL
boundary data. None of it is in the repository or the level.
