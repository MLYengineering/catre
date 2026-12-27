"""Regression and one-byte negative controls for the R21 nested vocabulary."""
from importlib.util import find_spec
import os
from pathlib import Path
from unittest import TestCase,skipUnless

from catre.check_document import read_regions
from catre.foundation import compact
from catre.lineage import records
from catre.spec_stream import ref
from tools import k13,k14,k15,k16,k18,k19,k20,key80


class KeyTests(TestCase):
    def test_existing_controls(self):
        for module,count in ((k13,2),(k14,2),(k15,4),(k16,4),(k18,4),(k19,2)):
            with self.subTest(module=module.__name__):
                raw = module.build('base')
                rows = key80.inspect(raw,strict=False)
                bad = [r for r in rows if r['actual']!=r['expected']]
                self.assertEqual(len(bad),count)
                other = 'ThreadingDepth' if module is k19 else 'Context'
                self.assertEqual({(r['kind'],r['actual'],r['key']) for r in bad},
                                 {('MFparameter',other,'e1')})
                with self.assertRaisesRegex(ValueError,'misbound display_parameter_mode'):
                    key80.inspect(raw)

    def test_all_new_variants(self):
        for name in k20.CASES:
            with self.subTest(case=name):
                rows = key80.inspect(k20.build(name))
                modes = [r for r in rows if r['kind']=='MFparameter']
                self.assertEqual([r['ea'] for r in modes],[53,54,76,77,115,116])
                self.assertEqual([r['target'] for r in modes],[29,32,66,69,101,97])
                self.assertEqual({r['key'] for r in modes},{'cd'})
                self.assertEqual(len(rows),35)

    def test_reference_offset_is_readable_but_cannot_drive_k20(self):
        raw = k20.build('base')
        region = read_regions(raw)[16]
        offsets = k20.check(raw)['position']['constraints']
        self.assertEqual(offsets,[118,120])
        for ea,mm in zip(offsets,(50,20),strict=True):
            with self.subTest(ea=ea):
                key, = [r for r in key80.inspect(raw) if r['ea']==ea and r['expected']=='mode']
                pos = region.offset+key['span'][0]-len(key80.TRAILER)-1
                self.assertEqual(raw[pos],0x82)
                changed = raw[:pos]+b'\x83'+raw[pos+1:]
                spec = read_regions(changed)[16].payload
                rows,words = records(spec)
                self.assertEqual([key80.constraint_mode(spec,rows[i],words) for i in offsets],
                                 [2 if i==ea else 1 for i in offsets])
                self.assertEqual(len(key80.inspect(changed,strict=False)),35)
                with self.assertRaisesRegex(ValueError,'not driving'):
                    key80.inspect(changed)
                with self.assertRaisesRegex(ValueError,'not driving'):
                    k20.drive(changed,ea,mm)

    def test_mode_needs_one_complete_typed_binding_in_the_same_row(self):
        raw = k20.build('base')
        spec = read_regions(raw)[16].payload
        rows,words = records(spec)
        row = rows[118]
        inner, = [r['span'][0] for r in key80.inspect(raw) if r['ea']==118 and r['expected']=='mode']
        value = inner-len(key80.TRAILER)-1
        prefix = b'\xfe'+ref(words,'mode_integer')
        outer = spec.index(prefix,row.offset,value)
        self.assertEqual(key80.constraint_mode(spec,row,words),1)
        for pos,data in ((outer,b'\0'),(value-1,b'\0'),(value,b'\x84'),(value+1,b'\0'),
                         (inner,ref(words,'Activity')),(inner+1,b'\0'),(inner+5,prefix)):
            with self.subTest(pos=pos),self.assertRaises(ValueError):
                bad = spec[:pos]+data+spec[pos+len(data):]
                key80.constraint_mode(bad,row,words)
        with self.assertRaises(ValueError):
            key80.constraint_mode(spec,rows[117],words)

    def test_one_wrong_key_or_marker(self):
        raw = k20.build('base')
        r = read_regions(raw)[16]
        rows,words = records(r.payload)
        for row in key80.inspect(raw):
            lo,hi = row['span']
            self.assertEqual(r.payload[lo:hi],ref(words,row['expected']))
            pos = r.offset+lo
            with self.subTest(ea=row['ea'],key=row['expected']):
                bad = raw[:pos]+ref(words,'Diameter')+raw[pos+1:]
                with self.assertRaisesRegex(ValueError,'misbound '):
                    key80.inspect(bad)
                self.assertEqual(read_regions(bad)[20].payload,read_regions(raw)[20].payload)
        offset = r.offset+next(q['span'][0] for q in key80.inspect(raw) if q['ea']==115)
        for pos in (offset-1,offset+1):
            with self.assertRaises(ValueError):
                key80.inspect(raw[:pos]+b'\0'+raw[pos+1:])
        # A syntactically valid MAvalue serial pointing at the Hole itself.
        end = r.offset+rows[115].link_end-1
        self.assertEqual(raw[end-2:end],compact(101))
        with self.assertRaisesRegex(ValueError,'parameter target kind'):
            key80.inspect(raw[:end-2]+compact(93)+raw[end:])

    @skipUnless(os.environ.get('CATRE_DEV48') and find_spec('catpart'),'local R21 dev and parser')
    def test_reference(self):
        reports = list(key80.development(Path(os.environ['CATRE_DEV48'])).values())
        self.assertIn('abstain',reports[0])
        self.assertEqual([v['parameter_keys'] for v in reports[1:]],
                         [{'9e':2},{'cf':8},{'e1':18},{'e1':18}])
        self.assertEqual([v['matches'] for v in reports[1:]],[35,38,28,28])
