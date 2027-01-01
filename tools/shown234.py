"""H-234: the displayed mesh of a CATPart, as points and triangles in mm, for a judge of a rebuilt solid.

    python3 -m tools.shown234 PART      one line of JSON: points, triangles, closed. Or why there is none

    mesh(raw) -> dict(points=[(x, y, z)], triangles=[(i, j, k)], closed=bool, pieces=int)

CATIA takes the corners of its mesh from the faces of the body. tools/cad/shown.mjs asks whether they lie on a solid that
was rebuilt from the features. `closed` says whether each side of a triangle has a partner. A mesh that is not closed lacks
faces, or its corners stand in the middle of a side.

Everything that is displayed comes out together: a further body, a surface or a moved copy too. The display is a cache. It
says what was shown when the part was saved, not that the features give it.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from struct import error as StructError

from tools import display232, profile98


class Refused(ValueError):
    pass


def _own(raw):
    """Triangles by points, read with tools.display232. Needs nothing but Python."""
    held = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATCGRCont']
    if len(held) != 1:
        raise Refused(f'{len(held)} displays')
    views, shut = display232.read(display232.unpacked(held[0]))
    if shut:
        raise Refused(shut[0][1])
    return [[tuple(at) for at, _ in tri] for view in views for patch in view.mesh.faces for tri in patch.triangles], len(views)


def _other(raw):
    """The same from catpart-parser, where it is installed (requirements.txt)."""
    try:
        from catpart.geometry.export import ExportError, export_mesh_with_faces
    except ImportError:
        raise Refused('catpart-parser is not installed') from None
    try:
        points, triangles = export_mesh_with_faces(raw)[1:3]
    except ExportError as why:
        raise Refused(str(why).split(':')[0]) from None
    return [[tuple(float(x) for x in points[i]) for i in tri] for tri in triangles], None


def mesh(raw):
    if not isinstance(raw, (bytes, bytearray)):
        raw = Path(raw).read_bytes()
    why = []
    for reader, read in (('display232', _own), ('catpart-parser', _other)):
        try:
            found, pieces = read(raw)
        except (ValueError, StructError, IndexError, KeyError) as exc:
            why.append(f'{reader}: {exc}')
            continue
        place = {}
        triangles = [t for t in (tuple(place.setdefault(p, len(place)) for p in tri) for tri in found) if len(set(t)) == 3]
        if triangles:
            sides = Counter(frozenset((t[i], t[i-1])) for t in triangles for i in range(3))
            return dict(points=list(place), triangles=triangles, closed=all(n == 2 for n in sides.values()), pieces=pieces, reader=reader)
        why.append(f'{reader}: no mesh')
    raise Refused('the display is not read. '+', '.join(why))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('part', type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(mesh(args.part)))
    except Refused as why:
        print(json.dumps(dict(points=[], triangles=[], why=str(why))))


if __name__ == '__main__':
    main()
