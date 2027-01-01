"""Complete parts for plates with rounded corners, more sides and slots, from a plan of catre CAD."""
import json
from math import hypot, pi
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
import zipfile

from catre import plates, studio
from tools import cad_bundle
from tools.test_native212 import plan, rect


def outline(corners):
    """Corners (x, y, radius), against the clock, as an outline of lines and arcs."""
    points, edges = [], []
    for i, (x, y, r) in enumerate(corners):
        (a, b, _), (c, d, _) = corners[i-1], corners[(i+1) % len(corners)]
        u, v = [(a-x)/hypot(a-x, b-y), (b-y)/hypot(a-x, b-y)], [(c-x)/hypot(c-x, d-y), (d-y)/hypot(c-x, d-y)]
        if not r:
            points.append([x, y])
            edges.append(['line'])
            continue
        cos = u[0]*v[0]+u[1]*v[1]
        reach = r*((1+cos)/(1-cos))**.5
        m = [u[0]+v[0], u[1]+v[1]]
        far = (r*r+reach*reach)**.5-r
        points += [[x+u[0]*reach, y+u[1]*reach], [x+v[0]*reach, y+v[1]*reach]]
        edges += [['arc', x+m[0]/hypot(*m)*far, y+m[1]/hypot(*m)*far], ['line']]
    return dict(points=points, edges=edges)


def slot(a, b, width):
    u = [(b[0]-a[0])/hypot(b[0]-a[0], b[1]-a[1])*width/2, (b[1]-a[1])/hypot(b[0]-a[0], b[1]-a[1])*width/2]
    n = [-u[1], u[0]]
    return dict(points=[[a[0]-n[0], a[1]-n[1]], [b[0]-n[0], b[1]-n[1]], [b[0]+n[0], b[1]+n[1]], [a[0]+n[0], a[1]+n[1]]],
                edges=[['line'], ['arc', b[0]+u[0], b[1]+u[1]], ['line'], ['arc', a[0]-u[0], a[1]-u[1]]])


PLATE = [(-40, -25, 5), (40, -25, 5), (40, 25, 5), (-40, 25, 5)]
NOTCH = [(-40, -25, 5), (40, -25, 5), (40, 25, 5), (15, 25, 4), (15, 10, 3), (-15, 10, 3), (-15, 25, 4), (-40, 25, 5)]
FIVE = [(-40, -25, 0), (40, -25, 0), (40, 5, 0), (20, 25, 0), (-40, 25, 0)]


def pad(profile, high=12):
    return {'kind': 'pad', 'name': 'Plate', 'plane': 'XY', 'from': 0, 'to': high, 'profile': profile}


def hole(x, y, d, n=1):
    return dict(kind='hole', name=f'Hole.{n}', x=x, y=y, diameter=d, depth=None)


def cut(profile, n=1):
    return {'kind': 'pocket', 'name': f'Slot.{n}', 'plane': 'XY', 'from': 0, 'to': 12, 'through': True, 'profile': profile}


class Plates(unittest.TestCase):
    def written(self, ops, volume):
        raw, report = studio.write(plan(ops))
        self.assertEqual(report['route'], 'complete', report.get('not_complete_because'))
        self.assertAlmostEqual(studio.solid(raw)['volume'], volume, 6)
        back, notes = studio.read(raw)
        self.assertEqual((notes, back.get('pending'), studio.agrees(studio.checked(plan(ops)), back)), ([], None, []))
        return raw

    def test_four_rounded_corners(self):
        area = 80*50-(4-pi)*25
        self.written([pad(outline(PLATE)), hole(10, 5, 6), hole(-20, 8, 8, 2)], (area-pi*(9+16))*12)
        self.written([pad(outline([(x, y, r) for (x, y, _), r in zip(PLATE, (2, 3, 4, 6))])), hole(0, 0, 10)], (80*50-(1-pi/4)*(4+9+16+36)-pi*25)*12)
        # The same outline drawn with the clock, and from an arc.
        back = outline(PLATE)
        n = len(back['points'])
        self.written([pad(dict(points=[back['points'][-i % n] for i in range(n)], edges=back['edges'][::-1])), hole(10, 5, 6)], (area-pi*9)*12)

    def test_random_plates_hold_what_their_outline_says(self):
        rng = random.Random(7)
        for _ in range(12):
            a, b, high = rng.randrange(20, 80), rng.randrange(20, 60), rng.choice((5, 12.5, 30))
            radii = [rng.choice((1, 2.5, 4, 6)) for _ in range(4)]
            ring = [(x*a/2, y*b/2, r) for (x, y), r in zip(((-1, -1), (1, -1), (1, 1), (-1, 1)), radii)]
            self.written([pad(outline(ring), high), hole(a/8, -b/8, 3)], (a*b-(1-pi/4)*sum(r*r for r in radii)-pi*2.25)*high)

    @unittest.skipUnless(plates.signed_part, 'the writers of other outlines are not in this checkout')
    def test_more_corners(self):
        self.written([pad(outline(FIVE)), hole(10, 5, 6), hole(-20, 8, 8, 2)], (80*50-200-pi*(9+16))*12)
        turned = (1-pi/4)*(4*25+2*16-2*9)
        self.written([pad(outline(NOTCH)), hole(30, -10, 6)], (80*50-30*15-turned-pi*9)*12)

    @unittest.skipUnless(plates.slot_part, 'the writer of slots is not in this checkout')
    def test_slots(self):
        area = lambda length, width: length*width+pi*width*width/4
        self.written([pad(rect(-40, -25, 80, 50)), hole(10, 5, 6), cut(slot((-20, -8), (-5, -8), 6))], (4000-pi*9-area(15, 6))*12)
        self.written([pad(rect(-40, -25, 80, 50)), cut(slot((-20, -8), (-5, -3), 6)), cut(slot((20, -8), (20, 8), 5), 2)], (4000-area(hypot(15, 5), 6)-area(16, 5))*12)

    def test_what_is_no_such_plate(self):
        rounded = outline(PLATE)
        away = dict(rounded, points=[[x+3, y] for x, y in rounded['points']], edges=[e if e[0] == 'line' else ['arc', e[1]+3, e[2]] for e in rounded['edges']])
        bent = dict(rounded, edges=[e if e[0] == 'line' else ['arc', e[1]+.3, e[2]] for e in rounded['edges']])
        for ops, why in (([pad(away), hole(0, 0, 5)], 'about the origin'), ([pad(bent), hole(0, 0, 5)], 'at an angle'), ([pad(rounded)], 'without holes'),
                         ([pad(rounded), dict(hole(0, 0, 5), depth=4)], 'not plain'), ([pad(rounded), cut(rect(-5, -5, 10, 10))], 'no straight slot'),
                         ([pad(outline([(-40, -25, 5), (40, -25, 5), (40, 25, 5), (-40, 25, 0)])), hole(0, 0, 5)], 'not rounded'),
                         ([pad(rounded), cut(slot((-10, 0), (10, 0), 5)), hole(20, 0, 5)], 'behind a slot')):
            with self.assertRaisesRegex(ValueError, why):
                plates.build(studio.checked(plan(ops)))
            self.assertEqual(studio.write(plan(ops))[1]['route'], 'specification')

    def test_the_archive_of_the_page_writes_them_too(self):
        """The browser holds only what tools.cad_bundle packs. A record that is read from a file has to be in it."""
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'new.zip').write_bytes(cad_bundle.build())
            zipfile.ZipFile(Path(folder, 'new.zip')).extractall(Path(folder, 'app'))
            ask = 'import json, sys; from catre import studio; print(studio.write(json.loads(sys.stdin.read()))[1]["route"])'
            done = subprocess.run([sys.executable, '-c', ask], input=json.dumps(plan([pad(outline(PLATE)), hole(10, 5, 6)])), capture_output=True, text=True, cwd=Path(folder, 'app'), env={k: v for k, v in os.environ.items() if k != 'PYTHONPATH'})
        self.assertEqual(done.stdout.strip(), 'complete', done.stderr[-500:])

    def test_area_and_middle(self):
        half = dict(points=[[-10, 0], [10, 0]], edges=[['line'], ['arc', 0, 10]])
        area, middle = plates.size(half)
        self.assertAlmostEqual(area, 50*pi, 9)
        self.assertAlmostEqual(middle[1], 40/3/pi, 9)
        self.assertEqual(sorted((*c.xy, c.radius) for c in plates.corners(outline(NOTCH))), sorted(map(lambda c: tuple(map(float, c)), NOTCH)))


if __name__ == '__main__':
    unittest.main()
