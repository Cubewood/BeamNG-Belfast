"""Write width=<DfI width> on every high/medium DfI-matched way (the widths T-406 feeds MapNG). Usage: in.osm dfi.json out.osm"""
import json, sys
import xml.etree.ElementTree as ET
src, dfi_path, out = sys.argv[1:4]
dfi = json.load(open(dfi_path, encoding="utf-8"))["ways"]
tree = ET.parse(src); n = 0
for w in tree.getroot().iter("way"):
    d = dfi.get(w.get("id"))
    if not d or d.get("tier") not in ("high", "medium"):
        continue
    for t in list(w.iter("tag")):
        if t.get("k") in ("width", "est_width", "width:carriageway"):
            w.remove(t)
    ET.SubElement(w, "tag", k="width", v=f"{d['width_m']:.1f}"); n += 1
tree.write(out, encoding="UTF-8", xml_declaration=True)
print("ways with DfI width", n)
