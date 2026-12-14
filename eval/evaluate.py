"""Evaluation harness. READ-ONLY for the agent (integrity-checked by run_loop.sh).

Splits:
  dev      every CATPart under corpus/ except corpus/heldout/ and corpus/revisions/
  heldout  corpus/heldout/  -> only aggregates are reported; gates must pass on BOTH splits
           (anti-overfitting: rules tuned on dev must generalise)

Per file:
  roundtrip      write(read(x)) == x
  coverage       computed HERE from part.segments: bytes in segments with kind != 'unknown'
  point/radius   STEP ground truth (same stem .stp/.step) found in part.brep (tolerance)
  features/params extracted
  patch_selftest each numeric param (max 5) *1.01 -> write -> read: new value, others unchanged,
                 patched file round-trips; independent reader oracles judge the patched file
  oracle (G5)    oracle/results.json {"<file>": true|false} from real CATIA open tests

Usage:
  python3 eval/evaluate.py                 full report + scoreboard row
  python3 eval/evaluate.py --check-final   exit 0 iff final gate passed
  python3 eval/evaluate.py --limit 30      quick dev subsample (no scoreboard row)
"""
from __future__ import annotations
import argparse
import csv
import json
import math
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_truth import truth  # noqa: E402
import oracles as oracle_mod  # noqa: E402

CORPUS = ROOT / "corpus"
RESULTS = ROOT / "eval" / "results"
SCOREBOARD = ROOT / "state" / "scoreboard.csv"
GATES = json.loads((ROOT / "eval" / "gates.json").read_text())
MIN_STEP_PAIRS = 10       # below: G2 skipped
MIN_ORACLE_SAMPLES = 20   # below: G4.5 skipped
PATCH_PARAMS_PER_FILE = 5


def close(a, b):
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-4, abs_tol=1e-6)
    except (TypeError, ValueError):
        return a == b


def recall(truth_vals, got_vals, key):
    if not truth_vals:
        return None
    got = list(got_vals)
    return sum(1 for t in truth_vals if any(key(t, g) for g in got)) / len(truth_vals)


def seg_coverage(segments):
    total = sum(s.length for s in segments)
    return sum(s.length for s in segments if s.kind != "unknown") / total if total else 0.0


def eval_file(cat: Path, catre, oracles) -> dict:
    r = {"file": str(cat.relative_to(CORPUS)), "error": None}
    data = cat.read_bytes()
    try:
        part = catre.read(cat)
        r["coverage"] = seg_coverage(part.segments)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "rt.CATPart"
            catre.write(part, out)
            r["roundtrip"] = out.read_bytes() == data
        r["features"] = len(part.features)
        r["params"] = len(part.parameters)
        step = next((cat.with_suffix(e) for e in (".stp", ".step", ".STP", ".STEP") if cat.with_suffix(e).exists()), None)
        r["has_step"] = bool(step)
        if step:
            pts, rad = truth(step)
            r["point_recall"] = recall(list(pts)[:2000], part.brep.points,
                                       lambda t, g: all(close(a, b) for a, b in zip(t, g)))
            r["radius_recall"] = recall(list(rad), part.brep.radii, close)
        r["patch"], r["oracle_votes"] = patch_selftest(cat, catre, part, oracles)
    except Exception as e:  # noqa: BLE001
        r["error"] = f"{type(e).__name__}: {e}"
        r["trace"] = traceback.format_exc(limit=3)
        r.setdefault("roundtrip", False)
        r.setdefault("coverage", 0.0)
    return r


def patch_selftest(cat, catre, part, oracles):
    numeric = {n: p.value for n, p in part.parameters.items()
               if isinstance(p.value, (int, float)) and not isinstance(p.value, bool)
               and p.value != 0 and math.isfinite(p.value)}
    if not numeric:
        return None, []
    ok, votes = 0, []
    names = list(numeric)[:PATCH_PARAMS_PER_FILE]
    for name in names:
        try:
            p2 = catre.read(cat)
            new = numeric[name] * 1.01
            catre.set_param(p2, name, new)
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "p.CATPart"
                catre.write(p2, out)
                p3 = catre.read(out)
                out2 = Path(td) / "p2.CATPart"
                catre.write(p3, out2)
                same_rt = out2.read_bytes() == out.read_bytes()
                changed = out.read_bytes() != cat.read_bytes()
                others = all(close(p3.parameters[n].value, v) for n, v in numeric.items()
                             if n != name and n in p3.parameters)
                good = (name in p3.parameters and close(p3.parameters[name].value, new)
                        and others and same_rt and changed)
                if good:
                    ok += 1
                    if oracles:
                        votes.append(oracle_mod.judge(cat, out, oracles))
        except Exception:  # noqa: BLE001
            pass
    return ok / len(names), votes


def mean(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else 0.0


def aggregate(rows, oracles):
    n = len(rows) or 1
    votes = [v for r in rows for v in r.get("oracle_votes", [])]
    judged = [v for v in votes if v and all(x != "n/a" for x in v.values())]
    agg = {
        "files": len(rows),
        "step_pairs": sum(1 for r in rows if r.get("has_step")),
        "errors": sum(1 for r in rows if r["error"]),
        "roundtrip_rate": sum(1 for r in rows if r.get("roundtrip")) / n,
        "coverage_mean": mean(r.get("coverage") for r in rows),
        "point_recall_mean": mean(r.get("point_recall") for r in rows),
        "radius_recall_mean": mean(r.get("radius_recall") for r in rows),
        "feature_files_rate": sum(1 for r in rows if r.get("features", 0) > 0) / n,
        "param_files_rate": sum(1 for r in rows if r.get("params", 0) > 0) / n,
        "patch_selftest_rate": mean(r.get("patch") for r in rows),
        "oracle_samples": len(judged),
        "oracle_accept_rate": (sum(1 for v in judged if all(x == "accept" for x in v.values())) / len(judged))
                              if judged else 0.0,
    }
    res = ROOT / "oracle" / "results.json"
    if res.exists():
        d = json.loads(res.read_text())
        agg["oracle_pass_rate"] = sum(1 for v in d.values() if v) / len(d) if d else 0.0
    return agg


def gates(agg):
    out = {}
    for g, req in GATES.items():
        if g == "final_gate":
            continue
        if g == "G2_geometry" and agg.get("step_pairs", 0) < MIN_STEP_PAIRS:
            out[g] = True  # skipped: too little STEP ground truth
            continue
        if g == "G4_5_reader_oracle" and agg.get("oracle_samples", 0) < MIN_ORACLE_SAMPLES:
            out[g] = True  # skipped: no independent reader available / too few samples
            continue
        out[g] = all(agg.get(k, 0.0) >= v for k, v in req.items())
    return out


def current_gate(gs):
    for g, ok in gs.items():
        if g != "G5_oracle" and not ok:
            return g
    return "done"


def collect(split):
    allf = sorted(p for p in CORPUS.rglob("*") if p.suffix.lower() == ".catpart")
    if split == "heldout":
        return [p for p in allf if (CORPUS / "heldout") in p.parents]
    return [p for p in allf if (CORPUS / "heldout") not in p.parents and (CORPUS / "revisions") not in p.parents]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-final", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    import catre  # noqa: E402
    oracles = oracle_mod.available()

    dev, held = collect("dev"), collect("heldout")
    if a.limit:
        dev, held = dev[:a.limit], []
    if not dev:
        print("CURRENT GATE: G0_corpus\nNO CORPUS: run Phase 0 (tools/fetch_manifest.py) to fill corpus/")
        return 1 if a.check_final else 0

    t0 = time.time()
    rows_dev = [eval_file(f, catre, oracles) for f in dev]
    rows_held = [eval_file(f, catre, oracles) for f in held]
    agg_dev, agg_held = aggregate(rows_dev, oracles), aggregate(rows_held, oracles)
    g_dev = gates(agg_dev)
    g_held = gates(agg_held) if rows_held else {g: True for g in g_dev}
    # corpus gate counts dev + heldout
    total = agg_dev["files"] + agg_held["files"]
    g_dev["G0_corpus"] = g_held["G0_corpus"] = total >= GATES["G0_corpus"]["files"]
    gs = {g: g_dev[g] and g_held.get(g, True) for g in g_dev}
    if a.check_final:
        return 0 if gs.get(GATES["final_gate"], False) and current_gate(gs) == "done" else 1

    report = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.time() - t0, 1),
              "oracles_available": sorted(oracles), "aggregate_dev": agg_dev, "aggregate_heldout": agg_held,
              "gates": gs, "gates_dev": g_dev, "gates_heldout": g_held, "current_gate": current_gate(gs),
              "worst_dev_files": sorted(rows_dev, key=lambda r: (r.get("roundtrip", False), r.get("coverage", 0)))[:10]}
    if not a.limit:
        RESULTS.mkdir(parents=True, exist_ok=True)
        # heldout rows are never written out in detail
        (RESULTS / f"{report['timestamp'].replace(':', '')}.json").write_text(
            json.dumps({**report, "rows_dev": rows_dev}, indent=2, default=str))
        SCOREBOARD.parent.mkdir(parents=True, exist_ok=True)
        new = not SCOREBOARD.exists()
        with SCOREBOARD.open("a", newline="") as f:
            w = csv.writer(f)
            keys = list(agg_dev.keys())
            if new:
                w.writerow(["timestamp", "current_gate", *[f"dev_{k}" for k in keys], *[f"held_{k}" for k in keys]])
            fmt = lambda v: round(v, 4) if isinstance(v, float) else v  # noqa: E731
            w.writerow([report["timestamp"], report["current_gate"],
                        *[fmt(agg_dev.get(k)) for k in keys], *[fmt(agg_held.get(k)) for k in keys]])

    print(f"CURRENT GATE: {report['current_gate']}")
    print(f"oracles: {', '.join(sorted(oracles)) or 'none'}")
    print(f"  {'metric':22s} {'dev':>9s} {'heldout':>9s}")
    for k, v in agg_dev.items():
        hv = agg_held.get(k, "")
        f = lambda x: f"{x:9.4f}" if isinstance(x, float) else f"{x!s:>9s}"  # noqa: E731
        print(f"  {k:22s} {f(v)} {f(hv)}")
    print("GATES: " + ", ".join(f"{g}={'PASS' if ok else 'fail'}" for g, ok in gs.items()))
    if not a.quiet:
        for r in report["worst_dev_files"][:5]:
            print(f"  worst: {r['file']} rt={r.get('roundtrip')} cov={r.get('coverage', 0):.2f} err={r['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
