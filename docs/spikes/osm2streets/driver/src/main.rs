//! T-405 spike driver: run osm2streets on one .osm file clipped to a boundary and write its GeoJSON outputs.
//! Usage: o2s_driver <input.osm> <boundary.geojson> <out_prefix> [std|dual|sidewalks]
use abstutil::Timer;
use anyhow::Result;
use geom::LonLat;
use osm2streets::{Filter, MapConfig, Transformation};

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let (input, boundary, out) = (&args[1], &args[2], &args[3]);
    let mode = args.get(4).map(|s| s.as_str()).unwrap_or("std");
    let clip = LonLat::read_geojson_polygon(boundary)?;
    let mut cfg = MapConfig::default();
    cfg.inferred_sidewalks = mode == "sidewalks";
    let mut timer = Timer::throwaway();
    let (mut net, _) = streets_reader::osm_to_street_network(&std::fs::read(input)?, Some(clip), cfg, &mut timer)?;
    let mut t = Transformation::standard_for_clipped_areas();
    if mode == "dual" {
        t.retain(|x| !matches!(x, Transformation::CollapseShortRoads));
        t.push(Transformation::MergeDualCarriageways);
    }
    net.apply_transformations(t, &mut timer);
    std::fs::write(format!("{out}_plain.geojson"), net.to_geojson(&Filter::All)?)?;
    std::fs::write(format!("{out}_lanes.geojson"), net.to_lane_polygons_geojson(&Filter::All)?)?;
    std::fs::write(format!("{out}_lane_markings.geojson"), net.to_lane_markings_geojson(&Filter::All)?)?;
    std::fs::write(format!("{out}_intersection_markings.geojson"), net.to_intersection_markings_geojson(&Filter::All)?)?;
    println!("country={} side={:?} roads={} intersections={}", net.config.country_code, net.config.driving_side,
             net.roads.len(), net.intersections.len());
    Ok(())
}
