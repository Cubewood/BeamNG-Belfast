#!/usr/bin/env node
// Which features of the OSM file the export read are yellow box junctions, by MapNG's own reader
// (services/ukYellowBoxes.js isYellowBoxWay, patch 0020), so the check and the export read the tags the same way.
//
//   node box_specs_runner.mjs <mapng-dir> <osm.json> <out.json>
//
// osm.json: the feature list the export read (areas/<name>/osm.json). Output: { "boxes": ["<feature id>", ...] }.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [mapngDir, osmPath, outPath] = process.argv.slice(2);
if (!mapngDir || !osmPath || !outPath) {
  console.error('usage: box_specs_runner.mjs <mapng-dir> <osm.json> <out.json>');
  process.exit(2);
}
const { isYellowBoxWay } = await import(pathToFileURL(path.join(mapngDir, 'services/ukYellowBoxes.js')).href);
const features = JSON.parse(fs.readFileSync(osmPath, 'utf8'));
const boxes = [];
for (const f of features) {
  if (f?.type === 'road_marking' && isYellowBoxWay(f.tags || {}, f.geometry || [])) boxes.push(String(f.id));
}
fs.writeFileSync(outPath, JSON.stringify({ boxes }));
