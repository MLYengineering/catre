"""M4 controls use the synthetic R21 plate only."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import m4_baseline as m4


class Controls(TestCase):
    def test_denominators(self):
        b = m4.baseline()
        self.assertEqual((b['files'], b['excluded_size'], b['surveyed']), (1256, 10, 1246))
        self.assertEqual((b['objects_read'], b['products_read']), (903, 105))
        self.assertEqual((b['scalar_self_checks'], b['scalar_trials']), (145, 151))
        self.assertIsNone(b['distinct_reversible_inputs'])
        self.assertFalse(b['native_edit_verified'])

    def test_file_copies_and_repeated_edits_do_not_inflate_counts(self):
        raw = (m4.reach154.ROOT/'examples/native/K5_13.CATPart').read_bytes()
        radius = dict(kind='sketch_radius', feature='Pocket_Circle', from_mm=15, to_mm=18)
        depth = dict(kind='feature_length', feature='Pocket_Circle',
                     member='FirstLimit.Dimension', from_mm=10, to_mm=12)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root/'requests.json'
            for name in ('a.CATPart', 'b.CATPart'):
                (root/name).write_bytes(raw)
            requests = [dict(file='a.CATPart', access=radius), dict(file='b.CATPart', access=depth)]
            manifest.write_text(json.dumps(requests))
            row = m4.trials(manifest)
            self.assertEqual((row['requests'], row['distinct_inputs'], row['distinct_reversible_inputs']),
                             (2, 1, 1))
            self.assertEqual(row['refusals_by_stage'], {})
            self.assertEqual(row['by_release']['R21']['driver_selected'], 1)
            self.assertFalse(row['native_edit_verified'])

            requests += [dict(file='a.CATPart', access=dict(radius, to_mm=15)),
                         dict(file='a.CATPart', access=dict(radius, feature='wrong')),
                         dict(file='../private.CATPart', access=radius)]
            manifest.write_text(json.dumps(requests))
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(m4.main(['--requests', str(manifest)]), 1)
            report = json.loads(out.getvalue())
            self.assertEqual(report['refusals_by_stage'], {'input': 1, 'driver': 2})
            self.assertEqual(report['distinct_reversible_inputs'], 1)
            for word in ('CATPart', 'Pocket_Circle', folder, 'wrong'):
                self.assertNotIn(word, out.getvalue())
            self.assertEqual((root/'a.CATPart').read_bytes(), raw)
            self.assertEqual((root/'b.CATPart').read_bytes(), raw)
            self.assertEqual(len(list(root.iterdir())), 3)

    def test_bad_manifest_never_discloses_the_path(self):
        err = StringIO()
        with TemporaryDirectory() as folder, redirect_stderr(err), self.assertRaises(SystemExit) as result:
            m4.main(['--requests', str(Path(folder)/'private.json')])
        self.assertEqual(result.exception.code, 2)
        self.assertNotIn('private.json', err.getvalue())
