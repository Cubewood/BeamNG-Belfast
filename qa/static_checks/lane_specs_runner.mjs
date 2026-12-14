#!/usr/bin/env node
// What the OSM tags of each road ask for in bus lane, cycle lane and kerbside yellow lines, by MapNG's own reader
// (services/ukLaneMarkings.js, patch 0019), so the check and the export read the tags the same way.
//
//   node lane_specs_runner.mjs <mapng-dir> <osm.json> <out.json>
//
// osm.json: the feature list the export read (areas/<name>/osm.json). Output: { "<feature id>": [{ kind, side, timed? }] }
// for the features that ask for something.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [mapngDir, osmPath, outPath] = process.argv.slice(2);
if (!mapngDir || !osmPath || !outPath) {
  console.error('usage: lane_specs_runner.mjs <mapng-dir> <osm.json> <out.json>');
  process.exit(2);
}
const { ukLaneMarkingSpecs } = await import(pathToFileURL(path.join(mapngDir, 'services/ukLaneMarkings.js')).href);
const features = JSON.parse(fs.readFileSync(osmPath, 'utf8'));
const out = {};
for (const f of features) {
  if (f?.type !== 'road' || !f.tags?.highway) continue;
  const specs = ukLaneMarkingSpecs(f.tags, f.tags.highway);
  if (specs.length) out[String(f.id)] = specs;
}
fs.writeFileSync(outPath, JSON.stringify(out));
