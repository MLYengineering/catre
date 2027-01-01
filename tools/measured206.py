"""H-206 against volumes that CATIA measured. Archived readings, no CATIA here.

    python3 -S -m tools.measured206                 64 parts of the session 2 package
    python3 -S -m tools.measured206 --plate DEV     also the CAAclean hole plate, by its digest

The 64 bodies were written by our tools and measured on opening by CATIA V5R21 SP0. The plate was
written and measured by CATIA, its volume stands in the producer's fixtures_manifest.json at 1df402e.
"""
import argparse
import io
import json
from math import dist
from pathlib import Path
import zipfile

from tools import brep206, radius207

PLATE = '99d71f79e7c1cd11f8f44e5be468812c2ea93292a4347bf28a1628c26acc0152'
PLATE_MM3 = 441247.239621105


def package():
    native, far, seen, n = radius207.readings(), [0., 0.], set(), 0
    with zipfile.ZipFile(io.BytesIO(radius207.PACKAGE.read_bytes())) as box:
        for k in range(1, 33):
            for side, leg in (('original', 'n'), ('edited', 'o')):
                mine = brep206.shown(box.read(f'E{k:02d}_{side}.CATPart'))[1].integrate()
                volume, centre = native[f'{leg}_e{k:02d}.opened']
                far = [max(far[0], abs(volume-mine['volume'])), max(far[1], dist(centre, mine['centroid']))]
                seen.add((round(volume, 4), *(round(c, 6)+0. for c in centre)))
                n += 1
    return dict(parts=n, distinct_bodies=len(seen), largest_volume_difference_mm3=far[0], largest_centroid_distance_mm=far[1])


def plate(folder):
    mine = brep206.shown((Path(folder)/PLATE).read_bytes())[1].integrate()['volume']
    return dict(measured_by_catia_mm3=PLATE_MM3, read_from_cgm_mm3=mine, difference_mm3=abs(mine-PLATE_MM3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--plate', type=Path)
    args = parser.parse_args()
    out = dict(package=package())
    if args.plate:
        out['plate'] = plate(args.plate)
    print(json.dumps(out, indent=1))
