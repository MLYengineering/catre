"""Diff variants of one part that differ in a single parameter.
Usage: python3 tools/diff_series.py <series_dir_name>
Compares consecutive files (raw and stream-wise). Changed regions reveal parameter
locations, length fields and checksums. -> work/diffs/<series>.json
"""
import difflib
import sys
from pathlib import Path
from common import CORPUS, WORK, load_buffers, dump_json


def ranges(a: bytes, b: bytes, limit=200):
    if len(a) == len(b):
        out, i = [], 0
        while i < len(a) and len(out) < limit:
            if a[i] != b[i]:
                j = i
                while j < len(a) and a[j] != b[j]:
                    j += 1
                out.append({"op": "replace", "a": [i, j], "a_hex": a[i:j].hex(), "b_hex": b[i:j].hex()})
                i = j
            else:
                i += 1
        return out
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [{"op": t, "a": [i1, i2], "b": [j1, j2], "a_hex": a[i1:i2][:64].hex(), "b_hex": b[j1:j2][:64].hex()}
            for t, i1, i2, j1, j2 in sm.get_opcodes() if t != "equal"][:limit]


def main(series):
    """series: name under corpus/series/, or any directory (e.g. corpus/revisions/<repo>);
    files are compared in path order (revision dirs are named by commit)."""
    base = CORPUS / "series" / series
    if not base.exists():
        base = Path(series)
    files = sorted(base.rglob("*.CATPart"))
    result = []
    for fa, fb in zip(files, files[1:]):
        ba, bb = load_buffers(fa), load_buffers(fb)
        pair = {"a": fa.name, "b": fb.name, "buffers": []}
        for (na, da), (nb, db) in zip(ba, bb):
            if len(da) > 2_000_000 and len(da) != len(db):
                pair["buffers"].append({"a": na, "b": nb, "skipped": "too large for seq diff"})
                continue
            pair["buffers"].append({"a": na, "b": nb, "len": [len(da), len(db)], "diffs": ranges(da, db)})
        result.append(pair)
        n = sum(len(x.get("diffs", [])) for x in pair["buffers"])
        print(f"{fa.name} vs {fb.name}: {n} changed regions")
    dump_json(result, WORK / "diffs" / f"{base.name}.json")


if __name__ == "__main__":
    main(sys.argv[1])
