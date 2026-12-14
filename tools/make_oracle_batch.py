"""Build a test batch for a human with a CATIA V5 licence (G5) and import the answers.

  python3 tools/make_oracle_batch.py build --n 20
      -> oracle/outbox/<id>_orig.CATPart, <id>_edit.CATPart, CHECKLIST.csv
         one allowlisted dimension candidate per part doubled (a realistic design edit, same byte length)
  python3 tools/make_oracle_batch.py import oracle/outbox/CHECKLIST.csv
      -> oracle/results.json  {"<id>_edit.CATPart": true|false}  (true = opens without error)

Checklist columns the tester fills: opens (y/n), damaged_warning (y/n), update_flag (y/n),
after_update_value (number shown in CATIA), geometry_changed_on_update (y/n), notes.
"""
import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import catre  # noqa: E402
from catre.indexed import DIMS

OUT = ROOT / "oracle" / "outbox"
COLS = ["id", "source", "parameter", "old_value", "new_value",
        "opens", "damaged_warning", "update_flag", "after_update_value", "geometry_changed_on_update", "notes"]


def build(n):
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    files = sorted(p for p in (ROOT / "corpus").rglob("*") if p.suffix.lower() == ".catpart"
                   and "heldout" not in p.parts and "revisions" not in p.parts)
    for f in files:
        if len(rows) >= n:
            break
        try:
            part = catre.read(f)
            cand = [(k, p.value) for k, p in part.parameters.items()
                    if k.split("#")[0] in DIMS and isinstance(p.value, float) and p.value > 0]
            if not cand:
                continue
            name, old = cand[0]
            catre.set_param(part, name, old * 2)
            pid = f"{len(rows):03d}"
            shutil.copy(f, OUT / f"{pid}_orig.CATPart")
            catre.write(part, OUT / f"{pid}_edit.CATPart")
            rows.append({"id": pid, "source": str(f.relative_to(ROOT)), "parameter": name,
                         "old_value": old, "new_value": old * 2})
        except Exception:  # noqa: BLE001
            continue
    with (OUT / "CHECKLIST.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} edit/original pairs in {OUT}")


def imp(path):
    res = {}
    for r in csv.DictReader(open(path)):
        if r.get("opens", "").strip().lower() in ("y", "n"):
            res[f"{r['id']}_edit.CATPart"] = r["opens"].strip().lower() == "y" and \
                r.get("damaged_warning", "").strip().lower() == "n"
    (ROOT / "oracle" / "results.json").write_text(json.dumps(res, indent=2))
    print(f"{len(res)} results -> oracle/results.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--n", type=int, default=20)
    i = sub.add_parser("import"); i.add_argument("csv")
    a = ap.parse_args()
    build(a.n) if a.cmd == "build" else imp(a.csv)
