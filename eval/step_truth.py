"""Independent STEP ground-truth parser for evaluation (must not import from tools/)."""
import re
from pathlib import Path

ENT = re.compile(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*?)\)\s*;", re.S)
NUM = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")
RADIUS_TYPES = {"CYLINDRICAL_SURFACE", "CIRCLE", "SPHERICAL_SURFACE", "CONICAL_SURFACE"}


def truth(path):
    data = Path(path).read_text(errors="ignore").split("DATA;", 1)[-1]
    points, radii = set(), set()
    for m in ENT.finditer(data):
        typ, args = m.group(2), m.group(3)
        nums = [float(x) for x in NUM.findall(re.sub(r"#\d+", "", re.sub(r"'[^']*'", "", args)))]
        if typ == "CARTESIAN_POINT" and len(nums) >= 3:
            points.add(tuple(round(v, 6) for v in nums[:3]))
        elif typ in RADIUS_TYPES and nums:
            radii.add(round(nums[0], 6))
        elif typ == "TOROIDAL_SURFACE" and len(nums) >= 2:
            radii.update(round(v, 6) for v in nums[:2])
    return points, radii
