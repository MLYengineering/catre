"""Phase 0: collect public CATIA files from GitHub (code search) into corpus/.
Needs a GitHub token: env GITHUB_TOKEN, or an authenticated `gh` CLI.
Usage: python3 tools/fetch_github.py --max 300
Records provenance in corpus/SOURCES.csv (url, repo, license, sha256).
Downloads STEP files with the same stem from the same repo directory when present.
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus" / "github"
SOURCES = ROOT / "corpus" / "SOURCES.csv"
# Size buckets work around the 1000-results cap per code-search query.
SIZE_BUCKETS = ["<20000", "20000..60000", "60000..150000", "150000..400000", "400000..1500000", ">1500000"]
MAX_FILE = 30 * 1024 * 1024


def token():
    t = os.environ.get("GITHUB_TOKEN")
    if t:
        return t
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        raise SystemExit("No GitHub token: set GITHUB_TOKEN or run `gh auth login`.")


def api(url, tok):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}",
                                               "Accept": "application/vnd.github+json",
                                               "User-Agent": "catia-re-corpus"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):  # rate limit
                time.sleep(30 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"rate-limited: {url}")


def download(url, tok, dest: Path):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}", "User-Agent": "catia-re-corpus"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def repo_license(repo, tok, cache):
    if repo not in cache:
        try:
            lic = api(f"https://api.github.com/repos/{repo}", tok).get("license") or {}
            cache[repo] = lic.get("spdx_id") or "NONE"
        except Exception:
            cache[repo] = "UNKNOWN"
    return cache[repo]


def raw_url(repo, branch, path):
    return f"https://raw.githubusercontent.com/{repo}/{branch}/{urllib.parse.quote(path)}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=300)
    ap.add_argument("--require-license", action="store_true",
                    help="only repos with a detected license (recommended)")
    a = ap.parse_args()
    tok = token()
    seen = set()
    if SOURCES.exists():
        seen = {row["sha256"] for row in csv.DictReader(SOURCES.open())}
    new_file = not SOURCES.exists()
    SOURCES.parent.mkdir(parents=True, exist_ok=True)
    out = SOURCES.open("a", newline="")
    w = csv.writer(out)
    if new_file:
        w.writerow(["local", "url", "repo", "license", "sha256", "step_local"])
    lic_cache, got = {}, 0

    for bucket in SIZE_BUCKETS:
        for page in range(1, 11):
            if got >= a.max:
                break
            q = urllib.parse.quote(f"extension:CATPart size:{bucket}")
            try:
                res = api(f"https://api.github.com/search/code?q={q}&per_page=100&page={page}", tok)
            except Exception as e:
                print("search error", e)
                break
            items = res.get("items", [])
            if not items:
                break
            for it in items:
                if got >= a.max:
                    break
                repo = it["repository"]["full_name"]
                lic = repo_license(repo, tok, lic_cache)
                if a.require_license and lic in ("NONE", "UNKNOWN", "NOASSERTION"):
                    continue
                branch = it["repository"].get("default_branch") or "HEAD"
                path = it["path"]
                local = CORPUS / repo.replace("/", "__") / Path(path).name
                try:
                    sha = download(raw_url(repo, branch, path), tok, local)
                except Exception as e:
                    print("dl error", path, e)
                    continue
                if not sha or sha in seen:
                    local.unlink(missing_ok=True)
                    continue
                seen.add(sha)
                step_local = ""
                for ext in (".stp", ".STP", ".step", ".STEP"):
                    sp = str(Path(path).with_suffix(ext))
                    try:
                        dest = local.with_suffix(ext)
                        if download(raw_url(repo, branch, sp), tok, dest):
                            step_local = str(dest.relative_to(ROOT))
                            break
                    except Exception:
                        continue
                w.writerow([str(local.relative_to(ROOT)), it["html_url"], repo, lic, sha, step_local])
                out.flush()
                got += 1
                print(f"[{got}] {repo}/{path} lic={lic} step={'yes' if step_local else 'no'}")
            time.sleep(7)  # code search: ~10 req/min
    out.close()
    print(f"done: {got} new CATParts")


if __name__ == "__main__":
    main()
