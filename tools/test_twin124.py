"""Public controls for the frozen file predictions. Native siblings stay local."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre.construct import integer
from catre.foundation import compact
from catre.spec_stream import ref
from tools import metadata92, twin124 as t
from tools.test_identity117 import nested_control
from tools.test_returned import change_dimension_only

BASE = (t.twin96.NATIVE/'K5_11.CATPart').read_bytes()
RECORD = Path(__file__).resolve().parents[1]/'state/h124.json'
LOCAL = os.environ.get('CATRE_TWIN124')


class Controls(TestCase):
    def test_partial_and_untrusted_inputs(self):
        with TemporaryDirectory() as name:
            folder = Path(name)
            (folder/'twin_first.CATPart').write_bytes(BASE)
            (folder/'twin_updated.CATPart').write_bytes(b'private')
            (folder/'twin_pending.CATPart').symlink_to(folder/'twin_first.CATPart')
            out = t.audit(folder)
            self.assertFalse(out['native_edit_verified'])
            self.assertNotIn('private', json.dumps(out))
            self.assertEqual([p['holds'] for p in out['predictions'].values()],
                             [True, False, True, None, None, None, None, None])
            self.assertIsNone(out['sketch_ids']['pending']['holds'])

    def test_roster_projection_is_not_equality(self):
        self.assertTrue(t.order(BASE)['holds'])
        result = t.order(nested_control(BASE))
        self.assertFalse(result['holds'])
        self.assertTrue(result['projected_order'])
        self.assertEqual((result['direct_members'], result['mode_members']), (2, 4))

    def test_geometry_alone_does_not_confirm_a_pending_edit(self):
        trial = change_dimension_only(BASE, 15, 18)
        result = t.pending(BASE, trial)
        self.assertEqual((result['dimension_mm'], result['cut_radius_mm']), (18, 15))
        self.assertEqual(result['reference_markers_changed'], 0)
        self.assertFalse(result['holds'])
        unchanged = t.update(BASE, BASE)
        self.assertFalse(unchanged['holds'])
        self.assertFalse(unchanged['updated_cut_matches'])

    def test_free_and_bound(self):
        free = (t.twin96.NATIVE.parent/'ladder/L3_blind.CATPart').read_bytes()
        self.assertEqual(t.stage(free)['constraints'], [])
        self.assertEqual(t.stage(BASE)['constraints'], [44])
        self.assertFalse(t.binding_steps(free, BASE, BASE)['holds'])

    def test_camera_extension_before_or_after_type(self):
        # Independent framing test. Keep unrelated field permutations unsupported.
        words = ['matrix', '$OSM_Xts', 'type', 'viewAngle', 'focus', 'zoom', 'Name']
        header = bytes(15)+compact(0)+integer(100000)
        extension = ref(words, '$OSM_Xts')+bytes.fromhex('81e8e01a37fefe')

        def make(order, saved=False):
            def field(key, size):
                code = (5 if saved else 3) if key == 'Name' else (3 if saved else 2)
                return ref(words, key)+compact(code)+b'\xe8'+bytes(size-4)+b'\xfe'
            fields = [ref(words, 'matrix')+compact(108 if saved else 60)+bytes.fromhex('e8e00737')
                      +compact(12)+compact(0)+(b'\xe6'+bytes(8))*12+b'\xfe',
                      field('type', 8), field('viewAngle', 16), field('focus', 16),
                      field('zoom', 16), field('Name', 9)]
            fields.insert(order, extension)
            return b''.join(fields)

        def run(order):
            with patch.object(metadata92, 'osm', lambda _, edit:
                              edit('CATCameraFeat', words, header, make(order), b'')):
                return metadata92.camera(b'', 100000, 100001)[1]
        for order in (1, 2):
            self.assertEqual(run(order), make(order, True))
        with self.assertRaisesRegex(ValueError, 'camera extension'):
            run(3)


@skipUnless(LOCAL, 'private first twin return')
class NativeReturn(TestCase):
    def test_frozen_predictions(self):
        report = t.audit(Path(LOCAL))
        self.assertEqual(report, json.loads(RECORD.read_text()))
        self.assertTrue(report['predictions']['F6']['updated_cut_matches'])
        self.assertEqual([k for k, v in report['predictions'].items() if not v['holds']],
                         ['F1', 'F3', 'F8'])

    def test_wrong_siblings(self):
        def read(name):
            return (Path(LOCAL)/('twin_'+name+'.CATPart')).read_bytes()
        self.assertFalse(t.resave(read('first'), read('pending'))['holds'])
        self.assertFalse(t.update(read('resave'), read('pending'))['holds'])
        self.assertFalse(t.pending(read('resave'), read('resave'))['holds'])
