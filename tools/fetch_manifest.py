"""Phase 0 (primary): build the corpus from catpart-parser's public manifests.

catpart-parser (Apache-2.0) publishes manifests of ~2,600 public CATIA V5 files on GitHub
(sha256, release, repo, path, source_url). This tool downloads them and verifies sha256.

Layout:
  corpus/dev/<repo>/<file>        manifests/corpus-manifest.csv, split == dev (agent may study)
  corpus/heldout/<repo>/<file>    heldout-v2-manifest.csv + corpus split != dev (agent must NOT open)
  corpus/revisions/<repo>/<commit>/<file>   revision-manifest.csv (same file, several commits)

Usage: python3 tools/fetch_manifest.py [--max N] [--parts-only]
"""
import argparse
import csv
import hashlib
import io
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
UPSTREAM_COMMIT = "231d15444908726dcb8db1e288e9b5adbe409f4b"  # pinned, 2026-12-14
BASE = f"https://raw.githubusercontent.com/MadManJohnSmith/catpart-parser/{UPSTREAM_COMMIT}/manifests/"
UA = {"User-Agent": "catia-re-corpus"}


def get(url, timeout=120):
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    return None


def rows(name):
    raw = get(BASE + name)
    if raw is None:
        raise SystemExit(f"cannot fetch manifest {name}")
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))


def safe(p: str) -> str:
    return p.replace("..", "_").lstrip("/")


def fetch(url, dest: Path, sha: str | None):
    if dest.exists() and (not sha or hashlib.sha256(dest.read_bytes()).hexdigest() == sha):
        return "cached"
    data = get(url)
    if data is None:
        return "fail"
    if sha and hashlib.sha256(data).hexdigest() != sha:
        return "sha-mismatch"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0, help="0 = all")
    ap.add_argument("--parts-only", action="store_true")
    a = ap.parse_args()
    jobs = []
    for r in rows("corpus-manifest.csv"):
        if a.parts_only and r["kind"] != "part":
            continue
        split = "dev" if r["split"] == "dev" else "heldout"
        jobs.append((r["source_url"], CORPUS / split / safe(r["repo"]) / Path(r["path"]).name, r["sha256"]))
    for r in rows("heldout-v2-manifest.csv"):
        if a.parts_only and r["kind"] != "part":
            continue
        if not r.get("source_url", "").startswith("http"):
            continue
        jobs.append((r["source_url"], CORPUS / "heldout" / safe(r["repo"]) / Path(r["path"]).name, r["sha256"]))
    for r in rows("revision-manifest.csv"):
        url = f"https://raw.githubusercontent.com/{r['repo']}/{r['commit']}/{r['path']}"
        jobs.append((url, CORPUS / "revisions" / safe(r["repo"]) / r["commit"][:10] / Path(r["path"]).name,
                     r.get("blob_sha256")))
    if a.max:
        jobs = jobs[:a.max]
    stats = {}
    for i, (url, dest, sha) in enumerate(jobs, 1):
        st = fetch(url, dest, sha)
        stats[st] = stats.get(st, 0) + 1
        if i % 50 == 0:
            print(f"{i}/{len(jobs)} {stats}")
    (CORPUS / "SOURCES.md").write_text(
        "Corpus built from catpart-parser public manifests (Apache-2.0 project; files belong to their "
        f"GitHub repositories and their licenses), pinned commit {UPSTREAM_COMMIT}.\n")
    print("done", stats)


if __name__ == "__main__":
    main()
