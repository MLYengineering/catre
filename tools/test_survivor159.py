"""End-to-end H-159 companion controls with fresh document identities and no design sidecar."""
import json
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, generator, plate_measure
from tools import repeat158, survivor159


class Survivor(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pair = repeat158.design()
        cls.source = cls.pair._render(repeat158.UID)

    def test_owner_cannot_be_substituted_even_at_the_same_point(self):
        for pair in (self.pair, self.pair.without_pocket()):
            raw = pair._render(repeat158.UID)
            retained = pair.without_hole(1)._render(repeat158.NEXT)
            _, _, binding = survivor159.verify_survivor(raw, retained, 2)
            self.assertEqual(binding['ids'], [4296, 4297, 4249, 4273, 4268, 4285, 4287, 4284, 4286])
            bare = generator.pad(140, 80, 16)
            base = bare.pocket(15, 10) if pair.recess else bare
            substitute = base.hole(38, -16, 10, positioned=True)._render(repeat158.NEXT)
            with self.assertRaisesRegex(ValueError, 'wrong surviving owner'):
                survivor159.verify_survivor(raw, substitute, 2)
            with self.assertRaisesRegex(ValueError, 'wrong surviving geometry'):
                survivor159.verify_survivor(raw, retained, 1)

    def test_removal_selection_and_reinsertion_guards(self):
        for number in (True, False, 0, 3, 1.0, '1'):
            with self.assertRaises(ValueError):
                self.pair.without_hole(number)
        lone = self.pair.without_hole(1)
        for action in (lambda: lone.without_hole(2), lambda: lone.hole(39, -16, 10),
                       lambda: lone.hole(-44, 21, 10, positioned=False),
                       lambda: lone.hole(-44, 0, 10), lambda: lone.hole(5, 5, 10)):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(lone.hole(-44, 21, 10), self.pair)
        self.assertEqual(self.pair.without_hole(2).hole(38, -16, 10), self.pair)

    def test_keep_second_then_reinsert_at_the_first_position(self):
        plan = self.pair.without_hole(1)
        raw = plan._render(repeat158.UID)
        for bad in ('hole1.diameter', 'hole2.diameter'):
            with self.assertRaises(ValueError):
                editor.edit(raw, bad, 12)
        for name, mm in (('hole.offset_x', 40), ('hole.offset_y', 14), ('hole.diameter', 12),
                         ('pocket.depth', 8), ('pocket.diameter', 28), ('pad.height', 19)):
            raw = editor.edit(raw, name, mm)
            self.assertEqual(editor.inspect(raw)['hole_slots'], [2])
        result = generator.inspect(raw)[0]
        self.assertEqual(result.hole(-44, 21, 10), generator.pad(140, 80, 19).pocket(14, 8)
                         .hole_pair((-44, 21, 10), (40, -14, 12)))
        self.assertEqual(result.without_pocket().insert_pocket(14, 8), result)

    def test_cli_remove_compare_edit_reopen_and_restore(self):
        def cli(*args, module='catre', ok=True):
            result = subprocess.run([sys.executable, '-m', module, *args], capture_output=True,
                                    text=True, cwd=Path(__file__).resolve().parents[1])
            self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
            if ok:
                return json.loads(result.stdout)
            self.assertNotIn('Traceback', result.stderr)

        with TemporaryDirectory() as work:
            root = Path(work)
            pair, one, wide, restored, fresh = [root/(c+'.CATPart') for c in 'abcde']
            meta = self.pair.without_pocket().save(pair)
            original = pair.read_bytes()
            remove = ('compose', '--from-part', pair, '--remove-hole', '1')
            cli(*remove, '--expect-sha256', '0'*64, one, ok=False)
            cli(*remove, '--expect-sha256', '0'*64, '--expect-sha256', meta['sha256'], one, ok=False)
            cli(*remove, '--from-part', pair, one, ok=False)
            cli(*remove, '--remove-hole', '2', one, ok=False)
            cli(*remove, '--remove-pocket', one, ok=False)
            cli(*remove, '--hole', '-44', '21', '10', one, ok=False)
            self.assertFalse(one.exists())
            info = cli(*remove, '--expect-sha256', meta['sha256'], one)
            self.assertEqual(info['hole_slots'], [2])
            self.assertEqual(info['specification_objects'], 93)
            saved = one.read_bytes()
            cli('compose', '--from-part', pair, '--remove-hole', '2', one, ok=False)
            self.assertEqual(one.read_bytes(), saved)
            check = ('--compare', pair, one, '--keep')
            compare = cli(*check, '2', module='tools.survivor159')
            self.assertEqual(compare['local_ids']['diameter'], 4268)
            self.assertEqual(compare['serials']['diameter'], 74)
            cli(*check, '1', module='tools.survivor159', ok=False)
            cli(*check, '1', '--keep', '2', module='tools.survivor159', ok=False)
            cli(*check, '2', '--compare', pair, one, module='tools.survivor159', ok=False)
            cli('compose', '--pad', '140', '80', '16', '--hole', '38', '-16', '10',
                '--positioned-hole', fresh)
            cli('--compare', pair, fresh, '--keep', '2', module='tools.survivor159', ok=False)
            self.assertEqual(cli('inspect', one)['hole_slots'], [2])
            cli('edit', one, 'hole.diameter', '14', wide)
            cli('compose', '--from-part', wide, '--hole', '-44', '21', '10', restored)
            self.assertEqual(generator.reopen(restored),
                             generator.pad(140, 80, 16).hole_pair((-44, 21, 10), (38, -16, 14)))
            self.assertEqual(pair.read_bytes(), original)
            self.assertEqual(one.read_bytes(), saved)


@skipUnless(find_spec('tools.editor156'), 'requires the M4 pending editor from main')
class Pending(TestCase):
    def test_select_by_alias_and_compare_projected_fields_before_update(self):
        from tools import crosscheck150 as c, editor156

        # H-150 reads the output frames separately. Both sides share the field decoder.
        for keep in (1, 2):
            base = repeat158.design().without_hole(3-keep)
            for plan in (base, base.without_pocket()):
                raw = plan._render(repeat158.UID)
                src = c.Source(raw)
                alias = 'Bore_Through' + ('_2' if keep == 2 else '')
                for field, value in [('Diameter', 10), ('V', abs(plan.bore.x)), ('H', abs(plan.bore.y))]:
                    with self.subTest(keep=keep, pocket=bool(plan.recess), field=field):
                        target = 14 if field == 'Diameter' else value+1
                        access = dict(feature=alias, from_mm=value, to_mm=target)
                        if field == 'Diameter':
                            access.update(kind='feature_length', member=field)
                        else:
                            access.update(kind='axis_distance', axis=field)
                        i = src.generated(access)
                        fields, stale, _ = src.spread(i)
                        predicted = c.Plan(fields, stale, None).project(src)
                        suffixes = c.length_suffixes(src, access)
                        made = editor156.edit(raw, i, target)
                        seen = c.Source(made)
                        self.assertTrue(editor156.verify(raw, made, i, target)['ok'])
                        self.assertEqual(predicted, c.observed(seen))
                        self.assertEqual(c.compare_lengths(suffixes, seen.data), 0)
                        plate_measure.check(made, **plan.geometry())
