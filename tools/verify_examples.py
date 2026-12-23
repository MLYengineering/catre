"""Reproduce the public H-044 controls and the candidates K5.11 to K5.13 locally without opening a CAD viewer."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "examples" / "native"


def verify(path, expected):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError(f"{path.name} hash mismatch in {path.parent.name}, got {digest}")
    return digest


def main():
    cases = {"K5_7.CATPart": "tools.k57", "K5_9.CATPart": "tools.k59",
             "K5_11.CATPart": "tools.k511", "K5_12.CATPart": "tools.k512", "K5_13.CATPart": "tools.k513"}
    rows = (REFERENCE / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    for name in ("K5_11", "K5_12", "K5_13"):
        rows += (REFERENCE / (name + ".sha256")).read_text(encoding="ascii").splitlines()
    hashes = {name: digest for digest, name in (line.split() for line in rows)}
    if hashes.keys() != cases.keys() or len(rows) != len(cases):
        raise ValueError("Unexpected example manifest")
    with tempfile.TemporaryDirectory() as tmp:
        for name, module in cases.items():
            digest = hashes[name]
            verify(REFERENCE / name, digest)
            trial = Path(tmp) / name
            subprocess.run([sys.executable, "-m", module, str(trial)], cwd=ROOT,
                           check=True, stdout=subprocess.DEVNULL, timeout=90)
            verify(trial, digest)
            if (ROOT / name).exists():
                verify(ROOT / name, digest)
            print(f"OK  {name}  {digest}")
    print("All examples reproduced. Native CATIA behavior remains untested.")


if __name__ == "__main__":
    main()
