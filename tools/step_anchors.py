"""Extract numeric anchors from a STEP file (minimal parser, AP203/AP214/AP242).
Usage: python3 tools/step_anchors.py corpus/x.stp  -> work/anchors/x.json
Also importable: parse_step(path) -> {'points': [...], 'radii': [...], 'entities': {...}}
"""
import re
import sys
from pathlib import Path
from common import WORK, dump_json

ENT = re.compile(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*?)\)\s*;", re.S)
NUM = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")
RADIUS_TYPES = {"CYLINDRICAL_SURFACE", "CIRCLE", "SPHERICAL_SURFACE", "CONICAL_SURFACE"}


def parse_step(path):
    text = Path(path).read_text(errors="ignore")
    data = text.split("DATA;", 1)[-1]
    ents = {}
    for m in ENT.finditer(data):
        ents[int(m.group(1))] = (m.group(2), m.group(3))
    points, radii = [], []
    for eid, (typ, args) in ents.items():
        body = re.sub(r"'[^']*'", "", args)  # drop names
        body_nums = [float(x) for x in NUM.findall(re.sub(r"#\d+", "", body))]
        if typ == "CARTESIAN_POINT" and len(body_nums) >= 3:
            points.append(tuple(body_nums[:3]))
        elif typ in RADIUS_TYPES and body_nums:
            radii.append(body_nums[0])
        elif typ == "TOROIDAL_SURFACE" and len(body_nums) >= 2:
            radii.extend(body_nums[:2])
    return {"points": points, "radii": radii, "entity_count": len(ents)}


def main(path):
    res = parse_step(path)
    out = WORK / "anchors" / f"{Path(path).stem}.json"
    dump_json(res, out)
    print(f"{len(res['points'])} points, {len(res['radii'])} radii -> {out}")


if __name__ == "__main__":
    main(sys.argv[1])
