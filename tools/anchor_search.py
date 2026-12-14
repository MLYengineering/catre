"""Search STEP anchor values inside a CATPart (raw + decompressed streams).
Usage: python3 tools/anchor_search.py <name>   (name = file stem in corpus/)
Output: work/anchor_hits/<name>.json with hits per encoding and dominant record strides.
"""
import struct
import sys
from collections import Counter, defaultdict
from common import CORPUS, WORK, load_buffers, dump_json
from step_anchors import parse_step

ENCODINGS = {"f64le": "<d", "f64be": ">d", "f32le": "<f"}
TRIVIAL = {0.0, 1.0, -1.0, 0.5, -0.5, 2.0}


def find_all(buf, needle):
    i = buf.find(needle)
    while i != -1:
        yield i
        i = buf.find(needle, i + 1)


def main(name):
    cat = next(CORPUS.rglob(f"{name}.CATPart"), None) or next(CORPUS.rglob(f"{name}.catpart"))
    step = next((p for p in CORPUS.rglob(f"{name}.*") if p.suffix.lower() in (".stp", ".step")), None)
    if not step:
        sys.exit(f"no STEP for {name}")
    anchors = parse_step(step)
    values = {v for pt in anchors["points"] for v in pt} | set(anchors["radii"])
    values = sorted(v for v in values if v not in TRIVIAL)
    bufs = load_buffers(cat)

    hits = []
    for bname, buf in bufs:
        for enc, fmt in ENCODINGS.items():
            for v in values:
                for off in find_all(buf, struct.pack(fmt, v)):
                    hits.append({"buf": bname, "enc": enc, "value": v, "offset": off})

    strides = defaultdict(Counter)
    by_buf = defaultdict(list)
    for h in hits:
        by_buf[(h["buf"], h["enc"])].append(h["offset"])
    for key, offs in by_buf.items():
        offs.sort()
        for a, b in zip(offs, offs[1:]):
            strides[f"{key[0]}|{key[1]}"][b - a] += 1

    found = {h["value"] for h in hits}
    res = {
        "name": name,
        "distinct_values": len(values),
        "values_found": len(found),
        "recall": round(len(found) / len(values), 4) if values else 0,
        "hits_per_buffer": {f"{k[0]}|{k[1]}": len(v) for k, v in by_buf.items()},
        "top_strides": {k: c.most_common(8) for k, c in strides.items()},
        "hits": hits[:5000],
    }
    dump_json(res, WORK / "anchor_hits" / f"{name}.json")
    print(f"{name}: {len(found)}/{len(values)} anchor values found; buffers: {res['hits_per_buffer']}")


if __name__ == "__main__":
    main(sys.argv[1])
