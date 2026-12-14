"""Independent reader oracles (G4.5). READ-ONLY for the agent.

An oracle answers: does an independent CATIA V5 reader accept this file, and does it see
the same structure as in the original? Used on patched outputs of the patch self-test.

Available oracles are auto-detected; none available -> G4.5 reported as skipped.
- cadmpeg      Rust CLI (Apache-2.0, github.com/cadmpeg/cadmpeg): `cadmpeg inspect <file>`
               Build: cargo install --git https://github.com/cadmpeg/cadmpeg cadmpeg
- cadexchanger CAD Exchanger SDK (commercial, trial license). Python module `cadexchanger`
               + license module `cadex_license` (from the SDK download). API calls below follow
               the SDK's Python samples; check them against your SDK version once.
Each oracle returns a signature (comparable summary) or raises/returns None on rejection.
"""
from __future__ import annotations
import hashlib
import shutil
import subprocess


def _cadmpeg(path):
    r = subprocess.run(["cadmpeg", "inspect", str(path)], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None
    # Signature: output with file-specific noise removed is too brittle; use line count of
    # structural lines that mention bodies/faces/surfaces as a coarse comparable summary.
    keys = [ln.strip() for ln in r.stdout.splitlines()
            if any(k in ln.lower() for k in ("body", "face", "surface", "edge", "shell"))]
    return hashlib.sha1("\n".join(sorted(keys)).encode()).hexdigest()[:12] + f":{len(keys)}"


def _cadex(path):
    import cadexchanger.CadExCore as cadex  # type: ignore
    import cadex_license as lic  # type: ignore
    if not getattr(_cadex, "_activated", False):
        if not cadex.LicenseManager.Activate(lic.Value()):
            raise RuntimeError("CAD Exchanger license activation failed")
        _cadex._activated = True
    model = cadex.ModelData_Model()
    reader = cadex.ModelData_ModelReader()
    if not reader.Read(cadex.Base_UTF16String(str(path)), model):
        return None
    return f"roots:{model.NumberOfRoots()}"


def available() -> dict:
    found = {}
    if shutil.which("cadmpeg"):
        found["cadmpeg"] = _cadmpeg
    try:
        import cadexchanger.CadExCore  # type: ignore  # noqa: F401
        import cadex_license  # type: ignore  # noqa: F401
        found["cadexchanger"] = _cadex
    except Exception:  # noqa: BLE001
        pass
    return found


def judge(original, patched, oracles: dict) -> dict:
    """Per oracle: 'accept' (patched read, same signature as original), 'changed' (read,
    different signature), 'reject' (patched not read), 'n/a' (original not read either)."""
    out = {}
    for name, fn in oracles.items():
        try:
            so = fn(original)
        except Exception:  # noqa: BLE001
            so = None
        if so is None:
            out[name] = "n/a"
            continue
        try:
            sp = fn(patched)
        except Exception:  # noqa: BLE001
            sp = None
        out[name] = "reject" if sp is None else ("accept" if sp == so else "changed")
    return out
