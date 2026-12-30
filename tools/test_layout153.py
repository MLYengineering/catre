"""Independent synthetic framing controls for H-153. All part copies stay local."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre.construct import frame, integer
from catre.foundation import compact
from catre.graph import compact_at, uint
from catre.sections import end_of
from catre.spec_stream import HEADER, parse, wrap
from catre.synchro import STALE, SYNCED, flag_at, parts
from tools import k24, session2, transfer152
from tools import layout153 as layout
from tools.pending149 import Part
from tools.test_transfer152 import source, toggle


RADII = ('E01', 'E20', 'E24', 'E31')


def fixture(key):
    """Build the input by wrapping complete frames, independently of reframe()."""
    raw, access = source(key)
    plan = transfer152.select(raw, access)
    a, d = plan.part, plan.driver
    s, h = a.spec, a.header(d)
    stream = parse(s)
    stop = end_of(s, stream.first, stream.last, 4)
    if key == 'E03':
        row = a.rows[d]
        f, = (f for fs in a.state.fields.values() for f in fs if f.name == 'Length' and f.operand == h.ident)
        layout.need(79 not in plan.ids and s[f.offset-6:f.offset-1] == integer(h.ident), 'test operand')
        before = s[stream.first+6:f.offset-6]+integer(79)+s[f.offset-1:row.offset]
        end = end_of(s, row.offset+7, row.end, 6)
        sub = frame(6, s[row.offset+13:h.ident_at]+compact(79)+s[h.clock_at:end])
        record = frame(5, s[row.offset+6:row.offset+7]+sub+s[end:row.end])
    else:
        constraint, = (i for i, links in a.state.links.items() if links.get('values') == [d])
        row = a.rows[constraint]
        _, body, end = parts(s, row)
        f, = (f for f in a.state.fields[constraint] if f.name == 'Activity')
        layout.need(s[f.offset-3:f.offset+4] == compact(f.operand)+bytes.fromhex('e8 d4 17 37 fe'),
                    'test activity')
        before = s[stream.first+6:row.offset]
        empty = compact(f.operand-2)+bytes.fromhex('e9 d4 17 04 37')
        sub = frame(7, s[body:f.offset-3]+empty+s[f.offset+3:end])
        record = frame(5, s[row.offset+6:body-6]+sub+s[end:row.end])
    objects = frame(4, before+record+s[row.end:stop])+s[stop:stream.last]
    spec = wrap(s[len(HEADER)+4:stream.first], objects, s[stream.last:uint(s, len(HEADER))], stream.words)
    regions = layout.read_regions(raw)
    slot, = (k for k, r in regions.items() if r.payload == s)
    return k24.assemble(regions, {slot: spec}), access


def radial(part, driver):
    c, = (i for i, links in part.state.links.items() if links.get('values') == [driver])
    f, = (f for f in part.state.fields[c] if f.name == 'Activity')
    return part.rows[c], f


def controls():
    """Compare every public layout against a fixed-width or a Pad-specific writer."""
    fixed = 0
    cases = {}
    for key in json.loads((session2.ROOT/'state/h152.json').read_text())['cases']:
        raw, access = source(key)
        plan = transfer152.select(raw, access)
        old = plan.trial(raw, pending=True)
        layout.need(layout.project(plan) == old, 'fixed regression')
        fixed += 1
        if key not in ('E03', *RADII):
            continue
        test, access = fixture(key)
        p = transfer152.select(test, access)
        a, i = p.part, p.driver
        made = layout.project(p)
        b = Part(made)
        parse(b.spec)
        stamp = uint(a.spec, a.header(i).clock_at+1)+1
        if key == 'E03':
            expected, _ = k24.edit(test, p.target, epoch=stamp)
            previous = Part(p.trial(test, pending=True))
            layout.need(previous.header(i).ident == 17 and b.header(i).ident == 4200, 'test identity')
        else:
            # H-152 on the original (already present) Activity, plus exactly
            # one synchronization bit and the first constraint clock.
            orig = Part(old)
            row, f = radial(orig, i)
            head, body, _ = parts(orig.spec, row)
            header = orig.spec[head:body-6]
            layout.need(header[-12:-7] == integer(stamp-1), 'test clock')
            expected = bytearray(old)
            expected[orig.spec_at+f.offset] ^= SYNCED
            pack_into('<I', expected, orig.spec_at+body-17, stamp)
        layout.need(expected == made, 'whole document')
        cases[key] = dict(from_mm=access['from_mm'], to_mm=p.target,
                          spec_delta=len(b.spec)-len(a.spec), complete_match=True)
    return dict(fixed_matches=fixed, synthetic_R21=cases, native_acceptance='open')


class Controls(TestCase):
    def test_synthetic_results(self):
        actual = controls()
        self.assertEqual(actual, json.loads((session2.ROOT/'state/h153.json').read_text()))
        self.assertEqual(actual['fixed_matches'], 21)
        self.assertEqual({k: r['spec_delta'] for k, r in actual['synthetic_R21'].items()},
                         {'E03': 1, **dict.fromkeys(RADII, -1)})

    def test_width_boundaries_and_product(self):
        for fresh, size in ((79, 1), (80, 2), (5119, 2), (5120, 5)):
            n, token = layout.identifier({fresh-2, 0, 0xffffffff}, fresh-1, compact(1))
            self.assertEqual((n, len(token), compact_at(token, 0)), (fresh, size, (fresh, size)))
        self.assertEqual(layout.identifier({78}, 80, integer(78)), (81, integer(81)))
        for top, product in ((78, 78), (78, 80), (0xfffffffd, 0xfffffffe)):
            with self.assertRaises(ValueError):
                layout.identifier({top}, product, compact(1))

    def test_each_length_and_pointer_is_needed(self):
        for key in ('E03', 'E01'):
            p = transfer152.select(*fixture(key))
            a, i = p.part, p.driver
            b = Part(layout.project(p))
            if key == 'E03':
                row = a.rows[i]
                length = row.offset+9
            else:
                row, _ = radial(a, i)
                length = parts(a.spec, row)[1]-4
            for pos in (len(HEADER), parse(a.spec).first+2, row.offset+2, length):
                broken = bytearray(b.spec)
                broken[pos:pos+4] = a.spec[pos:pos+4]
                with self.subTest(key=key, pos=pos), self.assertRaises(ValueError):
                    layout.check_frames(bytes(broken), {row.serial})

    def test_no_second_free_clock_or_extra_flag(self):
        raw, access = fixture('E01')
        p = transfer152.select(raw, access)
        old = uint(p.part.spec, p.part.header(p.driver).clock_at+1)
        with self.assertRaises(ValueError):
            layout.project(p, clock=old)
        predicted = layout.project(p, clock=old+17)
        b = Part(predicted)
        row, f = radial(b, p.driver)
        pos = parts(b.spec, row)[1]-17
        self.assertEqual(layout.compare(raw, access, lambda: predicted),
                         dict(initial=False, shared_clock=True, product=True))
        for at in (pos, pos+5, f.offset, flag_at(row)):
            broken = toggle(predicted, b.spec_at+at, STALE if at == flag_at(row) else 1)
            self.assertFalse(layout.compare(raw, access, lambda: broken)['shared_clock'])
        product = toggle(predicted, b.product_at+b.product_flag_at, STALE)
        self.assertFalse(layout.compare(raw, access, lambda: product)['product'])

    def test_refuse_before_reference(self):
        raw, access = fixture('E01')
        p = transfer152.select(raw, access)
        a = p.part
        row, f = radial(a, p.driver)
        axis, = (x for x in a.state.fields[row.serial] if x.name == 'CstAttr_DimensionAxis')
        for pos in (f.offset+2, f.offset-2, parts(a.spec, row)[1]-17,
                    axis.offset-1, axis.offset, axis.offset+1, axis.offset+2):
            with self.assertRaises(ValueError):
                layout.compare(toggle(raw, a.spec_at+pos), access, lambda: self.fail('consulted target'))
        with self.assertRaises(ValueError):
            layout.compare(raw, dict(access, to_mm=access['from_mm']), lambda: self.fail('consulted target'))


@skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
class Reader(TestCase):
    def test_roundtrip_and_static_mesh(self):
        from catpart.geometry.export import export_mesh_with_faces
        from catpart.rewrite import rewrite_file
        with TemporaryDirectory() as folder:
            for key in ('E03', *RADII):
                raw, access = fixture(key)
                made = layout.project(transfer152.select(raw, access))
                path, output = (Path(folder)/n for n in ('before.CATPart', 'after.CATPart'))
                path.write_bytes(made)
                rewrite_file(path, output)
                self.assertEqual(output.read_bytes(), made)
                self.assertEqual(export_mesh_with_faces(made)[1:3], export_mesh_with_faces(raw)[1:3])


@skipUnless(os.getenv('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
class RustReader(TestCase):
    def test_limit_owner_and_status(self):
        from tools.reader141 import _read
        raw, access = fixture('E03')
        p = transfer152.select(raw, access)
        for data, length, state in ((raw, 16, 'current'), (p.trial(raw), 20, 'current'),
                                    (p.trial(raw, pending=True), 20, 'stale'),
                                    (layout.project(p), 20, 'stale')):
            (design, _, _), findings = _read(os.environ['CATRE_CADMPEG141'], data)
            self.assertFalse(findings)
            pad, = (f for f in design['features'] if f.get('name') == 'Pad_Block')
            driver, = (x for x in design['parameters'] if x['name'] == 'Length'
                       and x['owner']['value'] == pad['id'])
            self.assertEqual(driver['value']['value'], length)
            self.assertEqual(design['scopes'][0]['current'][0]['status'], state)


if __name__ == '__main__':
    print(json.dumps(controls(), indent=2, sort_keys=True))
