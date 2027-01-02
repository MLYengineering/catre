"""A finished solid as a whole CATPart without features, from the plain data of the page."""
import copy
import json
from math import pi
import unittest

from catre import studio
from tools import import247


def plain(body, volume, area, centre):
    """What docs/cad/js/neutral.js gives, through JSON as in the page."""
    number = lambda held: {k: i for i, k in enumerate(held, 1)}
    at, of = number(body.points), number(body.edges)
    return json.loads(json.dumps(dict(points={at[k]: v for k, v in body.points.items()}, edges={of[k]: [at[e.start], at[e.end], e.arc and e.arc._asdict()] for k, e in body.edges.items()},
                                      faces=[[s._asdict(), [[[of[e], way] for e, way in ring] for ring in loops]] for s, loops in body.faces], volume=volume, area=area, centre=centre)))


BOX = plain(import247.box(60, 40, 20), 48000, 2*(2400+1200+800), [30, 20, 10])
ROD = plain(import247.prism([import247.circle(0, 0, 10)], 0, 30), pi*3000, pi*800, [0, 0, 15])


class OneSolid(unittest.TestCase):
    def test_it_is_written_and_read_as_an_imported_solid(self):
        for data, faces in ((BOX, 6), (ROD, 4)):
            raw, report = studio.one_solid(data, 'Mein Teil/1', 'Solid' if faces == 4 else 'Body 2')
            self.assertEqual((report['route'], report['faces'], report['bytes']), ('solid', faces, len(raw)))
            back, notes = studio.read(raw)
            self.assertEqual(([op['kind'] for op in back['operations']], notes), (['solid'], []))
            self.assertIn('Solid.1' if faces == 4 else 'Body_2', back['operations'][0]['name'])
            self.assertAlmostEqual(studio.solid(raw)['volume'], data['volume'], 4)

    def test_another_solid_or_a_broken_one_is_refused(self):
        wrong = dict(BOX, volume=48100)
        mirrored = dict(BOX, centre=[30, 20, -10])
        open_ = dict(BOX, faces=BOX['faces'][1:])
        ball = copy.deepcopy(ROD)
        ball['faces'][0][0]['kind'] = 'sphere'
        for data in (wrong, mirrored, open_, ball, dict(BOX, points={}), dict(BOX, edges={})):
            with self.assertRaises(studio.Refused):
                studio.one_solid(data)


if __name__ == '__main__':
    unittest.main()
