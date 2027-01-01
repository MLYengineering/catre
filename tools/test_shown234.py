"""H-234: the displayed mesh as points and triangles. The judge itself is tested in tools/cad/shown.test.mjs."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest import TestCase, main

from tools import shown234 as S

ROOT = Path(__file__).resolve().parents[1]


def volume(m):
    out = 0
    for t in m['triangles']:
        a, b, c = (m['points'][i] for i in t)
        out += a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0])
    return out/6


class ShownTests(TestCase):
    def test_a_shipped_plate(self):
        m = S.mesh(ROOT/'examples/native/K5_13.CATPart')
        self.assertEqual((m['closed'], m['pieces'], m['reader']), (True, 1, 'display232'))
        self.assertEqual([min(p[i] for p in m['points']) for i in range(3)], [-70, -40, 0])
        self.assertEqual([max(p[i] for p in m['points']) for i in range(3)], [70, 40, 16])
        self.assertTrue(0 < volume(m) < 140*80*16)
        self.assertEqual(len(m['points']), len(set(m['points'])))

    def test_a_part_without_a_mesh_is_refused_with_the_reason(self):
        part = next((ROOT/'examples/ablate').glob('A8*.CATPart'))
        with self.assertRaisesRegex(S.Refused, 'display232: '):
            S.mesh(part)
        out = StringIO()
        with redirect_stdout(out):
            S.main([str(part)])
        self.assertEqual(json.loads(out.getvalue())['triangles'], [])


if __name__ == '__main__':
    main()
