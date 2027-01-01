"""H-224: a part in the form of R18, and one with a short row, is read as the same plan. Both are led from parts written here."""
import struct
import unittest

from catre import studio
from catre.check_document import read_regions
from tools import empty192, forms224, k24, native212, rows187
from tools.graft172 import SPEC
from tools.test_native212 import BLOCK, DESIGNS, pad, plan
from tools.test_rows187 import early, frame


def led(raw, how):
    regions = read_regions(raw)
    return k24.assemble(regions, {SPEC: how(regions[SPEC].payload)})


def short(spec, kind='AREA'):
    """The specification with the row of the surface area written short, as public parts have such rows (H-172): lead 03, kind, role and serial."""
    doc = rows187.Spec(spec)
    i = next(i for i in range(len(doc.spans)) if doc.row(i)[0]['kind'] == kind)
    o, _, tokens, _ = doc.row(i)
    at = lambda role: next(spec[t.start:t.end] for t in tokens if t.kind == 'word' and t.role == role)
    (a, b), (c, d) = doc.spans[i], doc.link_spans[i]
    row = frame(5, b'\3'+at('kind')+at('role')+b'\xea'+struct.pack('<I', o['serial'])+b'\x99\x88\x77')
    objects, links = spec[doc.objects_at+6:a]+row+spec[b:doc.objects_end], spec[doc.links_at+6:c]+spec[c:d]+spec[d:doc.links_end]
    out = spec[:doc.objects_at]+frame(4, objects)+frame(8, links)+spec[doc.visual_at:doc.directory]
    directory = len(out)
    out = bytearray(out+spec[doc.directory:])
    struct.pack_into('<I', out, doc.types_at-4, directory)
    return bytes(out)


class Forms(unittest.TestCase):
    def test_the_same_plan_from_r18_and_past_a_short_row(self):
        for name, ops in DESIGNS.items():
            raw = studio.write(plan(ops))[0]
            want = studio.read(raw)
            self.assertEqual([n for n in want[1] if not n.endswith(forms224.DECIDES)], [], name)      # the side of a partial turn
            for how in (early, short):
                self.assertEqual(studio.read(led(raw, how)), want, (name, how.__name__))

    def test_a_feature_with_a_short_row_is_said(self):
        raw = studio.write(plan(DESIGNS['fillet']))[0]
        back, notes = studio.read(led(raw, lambda spec: short(spec, 'CstEdgeRibbon')))
        self.assertEqual(([o['name'] for o in back['operations']], notes), (['Pad.1'], ['EdgeFillet.1: it holds a short row, which is not read']))

    def test_a_pad_with_a_short_row_waits_for_the_stored_solid(self):
        raw = studio.write(plan([BLOCK, pad('B', dict(circle=[0, 0, 5]), 30), *DESIGNS['fillet'][1:]]), 'specification')[0]
        doubt = f'Pad.1: {forms224.DOUBTED}'
        for kind, want in (('PrismLimitType', [doubt]), ('MFparameter', []), ('2DPoint', []), ('ConstraintDYS', []), ('AREA', [])):
            self.assertEqual(studio.read(led(raw, lambda spec: short(spec, kind)))[1], want, kind)
        # The circle moves into the sketch of the block, where it is an opening. Written short it would be lost in silence.
        rows = native212.Rows(raw)
        one, two = (rows.uses(rows.find(n))[0] for n in ('Pad.1', 'B'))
        circle = next(s for s, o in rows.rows.items() if o['kind'] == '2DCircle' and o['link']['owner'] == two)
        rows.rows[circle]['link']['owner'] = one
        f = rows.field(one, '_FtrList')
        rows.put(one, '_FtrList', f['type'], f['marker'], f['tag'], 'link E8', [('to', s) for s in [*rows.link(one, '_FtrList'), circle]])
        raw = rows.raw()
        self.assertEqual(len(studio.read(raw)[0]['operations'][0]['inner']), 1)
        back, notes = studio.read(led(raw, lambda spec: short(spec, '2DCircle')))
        self.assertEqual(('inner' in back['operations'][0], doubt in notes), (False, True))

    def test_what_is_only_read_cannot_be_written(self):
        spec = read_regions(studio.write(plan(DESIGNS['fillet']))[0])[SPEC].payload
        for how in (early, short):
            with self.assertRaises(Exception):
                empty192.read(how(spec))
            rows = native212.Rows(None, how(spec))
            with self.assertRaises((TypeError, AttributeError, KeyError)):
                rows.raw()


if __name__ == '__main__':
    unittest.main()
