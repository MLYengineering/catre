"""Probe one file: header, entropy map, zlib streams (written to work/streams/), strings.
Usage: python3 tools/container_probe.py corpus/x.CATPart
"""
import sys
from pathlib import Path
from common import WORK, entropy, find_zlib_streams, strings, dump_json

WIN = 4096


def main(path):
    p = Path(path)
    data = p.read_bytes()
    zs = find_zlib_streams(data)
    sdir = WORK / "streams" / p.stem
    sdir.mkdir(parents=True, exist_ok=True)
    for h in zs:
        (sdir / f"{h['offset']:08x}.bin").write_bytes(h["data"])
    covered = sum(h["comp_len"] for h in zs)
    report = {
        "file": str(p),
        "size": len(data),
        "head_hex": data[:64].hex(" "),
        "head_ascii": data[:64].decode("latin-1"),
        "entropy_map": [round(entropy(data[i:i + WIN]), 2) for i in range(0, len(data), WIN)],
        "zlib_streams": [{k: v for k, v in h.items() if k != "data"} for h in zs],
        "zlib_coverage": round(covered / len(data), 4) if data else 0,
        "gaps": gaps(len(data), zs),
        "strings_raw": strings(data)[:500],
        "strings_streams": {f"{h['offset']:08x}": strings(h["data"])[:200] for h in zs},
    }
    out = WORK / "probe" / f"{p.stem}.json"
    dump_json(report, out)
    print(f"{p.name}: {len(data)} B, {len(zs)} zlib streams, coverage {report['zlib_coverage']:.1%} -> {out}")


def gaps(size, zs):
    res, pos = [], 0
    for h in zs:
        if h["offset"] > pos:
            res.append({"offset": pos, "length": h["offset"] - pos})
        pos = h["offset"] + h["comp_len"]
    if pos < size:
        res.append({"offset": pos, "length": size - pos})
    return res


if __name__ == "__main__":
    main(sys.argv[1])
