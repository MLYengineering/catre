"""H-151 synthetic controls. Optional independent readers never launch CATIA."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.archive import LE
from catre.check_document import read_regions
from catre.foundation import compact
from catre.graph import tables
from catre.spec_stream import dictionary
from tools import catalog151 as audit
from tools.k24 import assemble


def replace_stream(raw, old, new):
    regions = read_regions(raw)
    key, = (i for i, r in regions.items() if r.payload == old)
    return assemble(regions, {key: new})


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = audit.candidate('original')
        cls.spec, cls.prop = audit.streams(cls.after)
        cls.packet = audit.locators(cls.prop)[16].packet

    def test_population(self):
        actual = audit.survey()
        self.assertEqual(actual, json.loads((audit.ROOT/'state/h151.json').read_text()))
        self.assertEqual(set(actual['unresolved']),
                         {'E29_original.CATPart', 'E29_edited.CATPart', 'M29_mixed.CATPart'})
        for missing in actual['unresolved'].values():
            self.assertEqual([(m['kind'], m['slot'], m['serials']) for m in missing],
                             [('BrpRsur', 16, [92]), ('ShortBrpLocation', 16, [93])])

    def test_only_one_changed_stream(self):
        for side in ('original', 'edited'):
            before, after = audit.candidate(side)
            old, new = map(read_regions, (before, after))
            self.assertEqual(old.keys(), new.keys())
            self.assertEqual([old[i].name for i in old if old[i].payload != new[i].payload],
                             ['CATDocumentProperty'])
            self.assertEqual(sum(r.kind == 2 for r in new.values()), 30)
            self.assertEqual(audit.locators(audit.streams(after)[1])[16].usage, 4)
            self.assertFalse(audit.inspect(after)['unresolved'])
            self.assertFalse(audit.broken_serials(after))
        with self.assertRaises(ValueError):
            audit.candidate('mixed')

    def test_wrong_family_correct_name(self):
        encoded = b''.join(b';\1'+bytes([b]) for b in audit.BREP)
        self.assertEqual(self.prop.count(encoded), 1)
        wrong = self.prop.replace(encoded, encoded[:-1]+b'\0')
        part = replace_stream(self.after, self.prop, wrong)
        self.assertEqual(audit.inspect(part)['unresolved'], audit.inspect(self.before)['unresolved'])

    def test_wrong_path_usage_and_index(self):
        wrong = self.prop.replace(b';\1B;\1r;\1e;\1p', b';\1X;\1r;\1e;\1p')
        with self.assertRaisesRegex(ValueError, 'BrepAccess path'):
            audit.locators(wrong)
        packet = self.packet[:-11]+LE(2)+self.packet[-7:]
        part = replace_stream(self.after, self.prop, self.prop.replace(self.packet, packet))
        self.assertEqual(audit.inspect(part)['wrong_usage'], [16])
        with self.assertRaises(ValueError):
            audit.locators(self.prop.replace(b'$'+LE(16), b'$'+LE(15)))
        with self.assertRaises(ValueError):
            audit.locators(self.prop[:-1])

    def test_one_wrong_descriptor_and_one_wrong_link(self):
        rows, types = audit.objects(self.spec)
        changed = self.spec.replace(types[-1], compact(15)+types[-1][1:])
        part = replace_stream(self.after, self.spec, changed)
        self.assertEqual(audit.inspect(part)['unresolved'],
                         [dict(kind='ShortBrpLocation', slot=15, serials=[93])])
        p = rows[-1].link+8
        changed = self.spec[:p]+compact(0)+self.spec[p+1:]
        with self.assertRaisesRegex(ValueError, 'type selector'):
            audit.inspect(replace_stream(self.after, self.spec, changed))

    def test_swapped_siblings_and_duplicate_serial(self):
        rows, _ = audit.objects(self.spec)
        a, b = rows[-2:]
        swapped = bytearray(self.spec)
        i, j = a.link+8, b.link+8
        swapped[i], swapped[j] = swapped[j], swapped[i]
        with self.assertRaisesRegex(ValueError, 'BrepAccess type'):
            audit.inspect(replace_stream(self.after, self.spec, bytes(swapped)))
        i = self.spec.index(b'\xea'+LE(a.serial), a.offset, a.end)+1
        duplicate = self.spec[:i]+LE(rows[-3].serial)+self.spec[i+4:]
        with self.assertRaisesRegex(ValueError, 'duplicate serial'):
            audit.objects(duplicate)
        malformed = self.packet.replace(b';\1F;\1i;\1l;\1e', b';\1F;\1i;\1l;\1X')
        with self.assertRaisesRegex(ValueError, 'BrepAccess path'):
            audit.locators(self.prop.replace(self.packet, malformed))

    def test_broken_kind_requires_live_object(self):
        (_, _, words), = tables(self.spec)
        prefix = self.spec[:-len(dictionary(words))]
        broken = 'CATSpecObject_Broken'
        unused = prefix+dictionary(words+[broken])
        self.assertEqual(audit.broken_serials(replace_stream(self.after, self.spec, unused)), [])
        changed = prefix+dictionary([broken if w == 'BrpRsur' else w for w in words])
        part = replace_stream(self.after, self.spec, changed)
        self.assertEqual(audit.broken_serials(part), [92])
        with self.assertRaisesRegex(ValueError, 'broken object'):
            audit.inspect(part)


class Independent(TestCase):
    @skipUnless(os.getenv('CATRE_DEV83'), 'optional H-083 development files')
    def test_public_catalogs(self):
        self.assertEqual(audit.public_controls(Path(os.environ['CATRE_DEV83'])),
                         dict(absent=25, exact_packets=8, usage={4: 8, 8: 2, 10: 2, 12: 1, 20: 1, 26: 1}))

    @skipUnless(os.getenv('CATRE_CADMPEG141'), 'optional cadmpeg 1fed334')
    def test_rust_reader(self):
        from tools.reader141 import _read
        for side in ('original', 'edited'):
            before, after = [_read(os.environ['CATRE_CADMPEG141'], part)
                             for part in audit.candidate(side)]
            self.assertEqual(before, after)
            (design, geometry, _), findings = after
            self.assertEqual(findings, [])
            self.assertEqual(len(design['sketches']), 2)
            self.assertEqual(len(geometry['faces']), 11)
            ops = [f['definition']['operation']['kind'] for f in design['features']]
            self.assertEqual(ops.count('extrude'), 2)

    @skipUnless(find_spec('cadquery') and find_spec('catpart'), 'optional CadQuery and pinned mesh reader')
    def test_solid_and_display(self):
        from tools.audit_next import solid_from_tools, mesh_data, delta
        for side, height in (('original', 16), ('edited', 22)):
            before, after = audit.candidate(side)
            old, _ = solid_from_tools(before)
            new, volumes = solid_from_tools(after)
            self.assertAlmostEqual(delta(old, new), 0)
            self.assertAlmostEqual(volumes[-1], 140*80*height+60*30*10)
            self.assertAlmostEqual(new.BoundingBox().zlen, height+10)
            self.assertEqual(len(mesh_data(after)), 28)
            self.assertEqual(mesh_data(before), mesh_data(after))
