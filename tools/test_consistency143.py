"""H-143. Distinguish internal agreement, target agreement and native evidence."""
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import consistency143, features123 as kit, returned


def _path(key):
    rung = kit.BY_KEY[key]
    return rung.folder/rung.file


class Command(TestCase):
    def cli(self, expected, *paths):
        buffer = StringIO()
        with redirect_stdout(buffer):
            self.assertEqual(returned.main(['--parts', *map(str, paths)]), expected)
        self.assertNotIn('private', buffer.getvalue())
        rows = json.loads(buffer.getvalue())
        self.assertEqual(len(rows), len(paths))
        self.assertFalse(any(row['native_edit_verified'] for row in rows))
        return rows


class Controls(Command):
    def test_direct_and_refused_inputs(self):
        names = ('through', 'two', 'mixed', 'positioned')
        for r in self.cli(0, *map(_path, names)):
            self.assertEqual(r['through_hole']['status'], 'agree')
        with TemporaryDirectory() as root:
            link = Path(root)/'private'
            link.symlink_to(_path('through').resolve())
            data = Path(root)/'private_file'
            data.write_bytes(b'private')
            rows = self.cli(2, link, link.parent/'absent', data, _path('blind'))
        self.assertEqual([r['status'] for r in rows[:2]], ['refused', 'missing'])
        for r in rows[2:]:
            self.assertEqual(r['through_hole']['status'], 'unknown')

    def test_agreement_does_not_establish_the_expected_binding(self):
        with TemporaryDirectory() as root:
            name = 'features_positioned.CATPart'
            (Path(root)/name).write_bytes(_path('mixed').read_bytes())
            result = returned.check(Path(root))
        row = result['offline'][name]
        self.assertIs(result['native_edit_verified'], False)
        self.assertIs(row['checks']['position']['matches'], False)
        self.assertEqual(row['through_hole']['status'], 'agree')
        self.assertEqual(row['through_hole']['specification']['axis_distances_mm'], [])

    def test_partial_readings_and_numeric_ambiguity(self):
        judge = consistency143._judge
        a = dict(xy_mm=[0, 0], radius_mm=5, z_mm=[0, 25])
        b = dict(a, xy_mm=[1e-6, 0])
        rims = dict(entry_mm=[0, 0], exit_mm=[0, 0], radius_mm=5, z_mm=[0, 25])
        # Each reading agrees with the display tolerance. Model values differ.
        for mesh, status in [(None, 'unknown'), (rims, 'disagree')]:
            row = judge(a, b, mesh)
            self.assertEqual(row['status'], status)
            self.assertIsNone(row['outlier'])
            self.assertEqual(row['differences'], {'specification_vs_cgm': ['entry_x', 'exit_x']})
        self.assertIsNone(consistency143._reading(lambda raw: dict(a, radius_mm=float('nan')),
                                                  b'', 'xy_mm'))


@skipUnless(find_spec('scipy'), 'SciPy for cold controls')
class Moves(Command):
    def test_replay_position_radius_and_height_matrix(self):
        from tools import audit143
        path = Path(__file__).resolve().parents[1]/'state'/'h143.json'
        expected = json.loads(path.read_text(encoding='utf-8'))
        expected['independent_position_checks'] = None
        self.assertEqual(audit143.report(), expected)

    def test_isolated_changes_and_blank_sources(self):
        from tools import audit141, audit142, audit143
        for height in (25, 27):
            before = audit141.build('base', height)
            after = audit142._fresh('base', (-50, -25), height)
            for name, trial in audit143.variants(before, after):
                row = consistency143.inspect(trial)
                self.assertEqual(row['status'], 'disagree' if name else 'agree')
                self.assertEqual(row['outlier'], name)
                self.assertEqual(len(row['differences']), 2 if name else 0)
                for diff in row['differences'].values():
                    self.assertEqual(diff, ['entry_x', 'exit_x'])
            for name, key in audit143.REGIONS.items():
                row = consistency143.inspect(audit143.replace(after, key))
                self.assertEqual((row['status'], row['missing'], row['outlier']),
                                 ('unknown', [name], None))

    def test_no_majority_and_no_chronology(self):
        from tools import audit141, audit142, audit143
        base = audit141.build('base', 25)
        x = audit142._fresh('base', (-50, -25), 25)
        y = audit142._fresh('base', (-55, -20), 25)
        two_old = audit143.replace(base, 16, x)
        row = consistency143.inspect(two_old)
        self.assertEqual(row['outlier'], 'specification')  # the only NEW reading
        split = consistency143.inspect(audit143.replace(two_old, 20, y))
        self.assertEqual((split['status'], split['outlier']), ('disagree', None))
        self.assertEqual(len(split['differences']), 3)
        with TemporaryDirectory() as root:
            path = Path(root)/'features_positioned_stopped.CATPart'
            path.write_bytes(two_old)
            self.cli(1, _path('through'), path)
            self.cli(2, path, _path('blind'))
            result = returned.check(Path(root))
        item = result['offline'][path.name]
        self.assertIs(item['checks']['position']['matches'], None)
        self.assertEqual(item['through_hole'], row)
        self.assertIs(result['native_edit_verified'], False)
