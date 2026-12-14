"""Cut every highway way touching the Slice box (+100 m) from the pinned PBF into OSM XML for osm2streets.

Usage: extract_osm.py <pbf> <mapng.json bounds as json string or zip> <out.osm>
Tagged nodes keep their tags (signals, crossings, give-way, kerbs); turn restrictions whose from/to ways are kept are
written too. Same data date as the MapNG build (the pinned Geofabrik file).
"""
import json, sys, zipfile
from xml.sax.saxutils import quoteattr
import osmium

pbf, zip_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
meta = json.loads(zipfile.ZipFile(zip_path).read("levels/belfast_slice/mapng.json"))
b = meta["bounds"]
m_lat = 100 / 111320.0
m_lon = 100 / (111320.0 * 0.58)
box = (b["south"] - m_lat, b["west"] - m_lon, b["north"] + m_lat, b["east"] + m_lon)


def inside(lat, lon):
    return box[0] <= lat <= box[2] and box[1] <= lon <= box[3]


ways, coords = {}, {}


class W(osmium.SimpleHandler):
    def way(self, w):
        if "highway" not in w.tags:
            return
        locs = [(n.ref, n.location.lat, n.location.lon) for n in w.nodes if n.location.valid()]
        if len(locs) < 2 or not any(inside(la, lo) for _, la, lo in locs):
            return
        ways[w.id] = ({t.k: t.v for t in w.tags}, [n.ref for n in w.nodes])
        for ref, la, lo in locs:
            coords[ref] = (la, lo)


W().apply_file(pbf, locations=True)
print("ways", len(ways), "nodes", len(coords), flush=True)

node_tags = {}
fp = osmium.FileProcessor(pbf, osmium.osm.NODE).with_filter(
    osmium.filter.KeyFilter("highway", "crossing", "traffic_signals", "kerb", "barrier", "junction", "railway"))
for n in fp:
    if n.id in coords:
        node_tags[n.id] = {t.k: t.v for t in n.tags}
print("tagged nodes", len(node_tags), flush=True)

rels = {}
fp = osmium.FileProcessor(pbf, osmium.osm.RELATION).with_filter(osmium.filter.KeyFilter("type"))
for r in fp:
    if r.tags.get("type") != "restriction":
        continue
    mem = [(m.type, m.ref, m.role) for m in r.members]
    if all((t != "w" or ref in ways) and (t != "n" or ref in coords) for t, ref, _ in mem):
        rels[r.id] = ({t.k: t.v for t in r.tags}, mem)
print("restrictions", len(rels), flush=True)

with open(out, "w", encoding="utf-8") as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6" generator="t405 extract">\n')
    f.write(f'<bounds minlat="{box[0]:.7f}" minlon="{box[1]:.7f}" maxlat="{box[2]:.7f}" maxlon="{box[3]:.7f}"/>\n')
    for nid in sorted(coords):
        la, lo = coords[nid]
        tags = node_tags.get(nid)
        if tags:
            f.write(f'<node id="{nid}" version="1" lat="{la:.7f}" lon="{lo:.7f}">')
            f.write("".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in tags.items()))
            f.write("</node>\n")
        else:
            f.write(f'<node id="{nid}" version="1" lat="{la:.7f}" lon="{lo:.7f}"/>\n')
    for wid in sorted(ways):
        tags, refs = ways[wid]
        f.write(f'<way id="{wid}" version="1">' + "".join(f'<nd ref="{r}"/>' for r in refs if r in coords))
        f.write("".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in tags.items()) + "</way>\n")
    tmap = {"n": "node", "w": "way", "r": "relation"}
    for rid in sorted(rels):
        tags, mem = rels[rid]
        f.write(f'<relation id="{rid}" version="1">')
        f.write("".join(f'<member type="{tmap[t]}" ref="{ref}" role={quoteattr(role)}/>' for t, ref, role in mem))
        f.write("".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in tags.items()) + "</relation>\n")
    f.write("</osm>\n")
print("wrote", out)
