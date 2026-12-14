"""Scan corpus/, pair CATPart with STEP, record header and size. -> work/corpus.json"""
import hashlib
import sys
from common import CORPUS, WORK, dump_json

STEP_EXT = {".stp", ".step"}


def main():
    items = []
    for cat in sorted(CORPUS.rglob("*")):
        if cat.suffix.lower() != ".catpart":
            continue
        step = next((cat.with_suffix(e) for e in [".stp", ".step", ".STP", ".STEP"] if cat.with_suffix(e).exists()), None)
        data = cat.read_bytes()
        items.append({
            "name": cat.stem,
            "catpart": str(cat.relative_to(CORPUS)),
            "step": str(step.relative_to(CORPUS)) if step else None,
            "series": cat.parent.name if cat.parent.parent.name == "series" else None,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "head_ascii": data[:32].decode("latin-1"),
            "head_hex": data[:32].hex(" "),
        })
    dump_json(items, WORK / "corpus.json")
    paired = sum(1 for i in items if i["step"])
    print(f"{len(items)} CATParts, {paired} with STEP -> work/corpus.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
