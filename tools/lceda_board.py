"""Print a board's outline and mounting holes from an LCEDA Pro project (.epro2).

Provenance tool for src/boards.py: re-derives the numbers from the vendor's
PCB design file instead of trusting a copy.

    python3 tools/lceda_board.py PROJECT.epro2 [DESIGNATOR ...]

Default designators: M1 M2 M3 M4 (mounting holes). Also used for the
display connectors: ... PROJECT.epro2 FPC2 FPC3

Bottom-layer parts in this file are placed as footprint mirrored in Y
(y -> -y), then rotated by the component angle (checked against track ends).

Standard library only. Units in the file are mil (canvas unit); printed in
mil and mm.
"""

import collections
import json
import sys
import zipfile

MIL = 0.0254


def records(text):
    """Yield (doc head, meta, payload) from an LCEDA Pro .epru stream."""
    doc = None
    for line in text.splitlines():
        if "||" not in line:
            continue
        a, b = line.split("||", 1)
        try:
            meta = json.loads(a)
            body = b.rstrip("|")
            payload = json.loads(body) if body else None
        except ValueError:
            continue
        if meta.get("type") == "DOCHEAD":
            doc = payload
        yield doc, meta, payload


def main(path, designators):
    z = zipfile.ZipFile(path)
    epru = next(i for i in z.infolist() if i.filename.endswith(".epru"))
    recs = list(records(z.read(epru).decode("utf-8")))

    attrs, comps = collections.defaultdict(dict), {}
    for doc, m, p in recs:
        if not doc or doc.get("docType") != "PCB" or not p:
            continue
        if m["type"] == "POLY" and p.get("polyType") == "BOARD_OUTLINE":
            print("board outline (layer %s): %s" % (p["layerId"], p["path"]))
            if p["path"][0] == "R":
                _, x, y, w, h, _rot, r = p["path"]
                print("  -> %.3f x %.3f mm, corner radius %.3f mm" % (w * MIL, h * MIL, r * MIL))
        if m["type"] == "COMPONENT":
            comps[m["id"]] = p
        if m["type"] == "ATTR" and p.get("parentId"):
            attrs[p["parentId"]][p.get("key")] = p.get("value")

    titles, shapes = {}, collections.defaultdict(list)
    for doc, m, p in recs:
        if doc and doc.get("docType") == "FOOTPRINT" and p:
            if m["type"] == "META":
                titles[doc["uuid"]] = p.get("title")
            if m["type"] == "POLY" and p.get("layerId") in (3, 13, 48):
                nums = [v for v in p.get("path", []) if isinstance(v, (int, float))]
                shapes[doc["uuid"]] += list(zip(nums[0::2], nums[1::2]))

    fps = set()
    for cid, c in comps.items():
        des = str(attrs[cid].get("Designator", ""))
        if des in designators:
            fp = attrs[cid].get("Footprint")
            fps.add(fp)
            print("%s: (%.4f, %.4f) mil = (%.3f, %.3f) mm, angle %s, layer %s (1 top, 2 bottom), "
                  "footprint %s %r" % (des, c["x"], c["y"], c["x"] * MIL, c["y"] * MIL,
                                       c.get("angle"), c.get("layerId"), fp, titles.get(fp)))
            pts = shapes.get(fp)
            if pts:
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                print("  footprint shape outline: x %.1f..%.1f, y %.1f..%.1f mil (footprint coords)"
                      % (min(xs), max(xs), min(ys), max(ys)))

    for doc, m, p in recs:
        if doc and doc.get("uuid") in fps and m["type"] in ("VIA", "META"):
            if m["type"] == "META":
                print("footprint %s: %s %s" % (doc["uuid"], p.get("title"), p.get("tags")))
            else:
                d = p["holeDiameter"]
                print("footprint %s: drill %.4f mil = %.3f mm" % (doc["uuid"], d, d * MIL))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:] or ["M1", "M2", "M3", "M4"])
