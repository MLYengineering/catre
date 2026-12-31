"""H-149: the pending mark. Needs SciPy for the generators. No CATIA session ran on these parts.

The native measurement is recorded in state/h149.json. It is repeated only where the saves of the second
native session are present: set CATRE_RETURN2 to that folder.
"""
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import SkipTest, TestCase, main

from catre.synchro import STALE, SYNCED, flag_at
from tools import pending149
from tools.pending149 import RECORD, Part, Refused, apply, compare, observe, plan


class RecordTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(RECORD.read_text(encoding='ascii'))

    def test_what_the_native_pairs_showed(self):
        native = self.record['native_harvest']
        self.assertEqual(native['specimens'], 28)
        self.assertEqual(len(native['prediction_exact']), 23)
        self.assertEqual(len(native['written_identical']), 21)
        # Every miss is named: three sketch constraints, a moved point and a changed limit type.
        missed = {k: r for k, r in native['cases'].items() if not r['exact']}
        self.assertEqual(sorted(missed), ['circle_radius', 'hole_moved', 'plate_big', 'pocket_through', 'sketch_cst'])
        for key in ('circle_radius', 'plate_big', 'sketch_cst'):
            row = missed[key]
            self.assertEqual([m[1:] for m in row['markers']['missing']], [['ConstraintDYS', 'Activity']])
            self.assertEqual((row['markers']['extra'], row['flags']['missing'], row['flags']['extra']), ([], [], []))
        # Features the model was never fitted on.
        for key in ('hole_cbore', 'hole_thread', 'shaft', 'pattern_rect', 'mirror', 'boolean_add', 'fillet',
                    'chamfer', 'shell', 'pad_sym', 'formula'):
            self.assertTrue(native['cases'][key]['exact'], key)
        self.assertTrue(all(r['product_stale'] for r in native['cases'].values()))
        self.assertIs(self.record['catia_tested'], False)

    def test_no_path_and_no_part_in_the_record(self):
        text = RECORD.read_text(encoding='ascii')
        for word in ('C:\\\\', 'catre-session2', 'Users'):
            self.assertNotIn(word, text)


class WriterTests(TestCase):
    @classmethod
    def setUpClass(cls):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed to build the parts')
        from tools import k513
        cls.source = k513.build()[0]
        cls.part = Part(cls.source)
        cls.radius, = cls.part.find('LENGTH', 'Radius', 15.0)
        cls.made = apply(cls.source, {cls.radius: 18.0})

    def test_the_mark_that_catia_took(self):
        # A6 of the second native session: built by another tool, taken by CATIA at a plain update.
        self.assertTrue(pending149.control())

    def test_the_plan_is_what_the_written_part_shows(self):
        cleared, stale = plan(self.part, {self.radius})
        self.assertEqual((len(cleared), len(stale)), (14, 9))
        seen = observe(self.source, self.made)
        self.assertEqual((seen['markers'], seen['flags'], seen['content']), (set(cleared), stale, [self.radius]))
        self.assertTrue(seen['product_stale'])
        self.assertEqual(seen['other'], [])
        self.assertTrue(compare(self.source, self.made)['exact'])
        self.assertEqual(len(self.made), len(self.source))
        self.assertEqual(Part(self.made).value(self.radius), 18.0)

    def test_only_specification_and_product_change(self):
        from tools import profile98
        a = {e['type']: e['payload'] for e in profile98.catalog(self.source)[0]}
        b = {e['type']: e['payload'] for e in profile98.catalog(self.made)[0]}
        self.assertEqual({k for k in a if a[k] != b[k]}, {'CATPrtCont', 'CATProdCont'})
        self.assertEqual(sum(x != y for x, y in zip(a['CATProdCont'], b['CATProdCont'])), 1)

    def test_one_missing_bit_is_seen(self):
        cleared, stale = plan(self.part, {self.radius})
        field = sorted(cleared.items())[0][1]
        wrong = bytearray(self.made)
        wrong[self.part.spec_at+field.offset] |= SYNCED
        found = compare(self.source, bytes(wrong))
        self.assertFalse(found['exact'])
        self.assertEqual(len(found['markers']['extra']), 1)
        wrong = bytearray(self.made)
        wrong[self.part.spec_at+flag_at(self.part.rows[sorted(stale)[0]])] &= ~STALE
        found = compare(self.source, bytes(wrong))
        self.assertFalse(found['exact'])
        self.assertEqual(len(found['flags']['extra']), 1)

    def test_refusals(self):
        for edits, reason in (({self.radius: 15.0}, 'same_value'), ({}, 'no_edit'),
                              ({2: 18.0}, 'not_a_scalar_parameter')):
            with self.assertRaises(Refused) as caught:
                apply(self.source, edits)
            self.assertEqual(str(caught.exception), reason)
        with self.assertRaises(Refused) as caught:
            apply(self.made, {self.radius: 20.0})
        self.assertEqual(str(caught.exception), 'already_pending')

    def test_all_32_pairs_as_pending_parts(self):
        from tools import profile98
        record = json.loads(RECORD.read_text(encoding='ascii'))['pending_pairs']
        made = pending149.pending_pairs()
        self.assertEqual(len(made), 32)
        identities = set()
        for name, (raw, pair, edits) in made.items():
            row = record[name]
            self.assertEqual((sha256(raw).hexdigest(), len(raw), row['pair']), (row['sha256'], row['bytes'], pair), name)
            streams = {e['type']: e['payload'] for e in profile98.catalog(raw)[0]}
            identities.add(sha256(streams['CATProdCont']).hexdigest())
            part = Part(raw)
            self.assertTrue(part.pending, name)
            self.assertGreaterEqual(row['stale_objects'], 4, name)
        self.assertEqual(len(identities), 32)


class NativeTests(TestCase):
    """Only where the returned saves are present. They are not published."""
    def test_the_recorded_native_cases_reproduce(self):
        folder = os.environ.get('CATRE_RETURN2')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_RETURN2 is not set')
        found = pending149.harvest(folder)
        self.assertEqual(found, json.loads(RECORD.read_text(encoding='ascii'))['native_harvest']['cases'])


class ReachTests(TestCase):
    """H-170: where the plan goes from a reference that has no link of its own."""
    class Stub:
        def __init__(self, links, by_ident, opaque=()):
            self.state = SimpleNamespace(links=links, opaque=set(opaque))
            self.by_ident, self.followed, self.found = by_ident, set(), set()

        def target(self, i, field):
            return set(self.found)

    @staticmethod
    def field(name, operand):
        return SimpleNamespace(name=name, operand=operand)

    def reach(self, stub, i, name, operand):
        return pending149.Part.reach(stub, i, self.field(name, operand))

    def test_one_other_object_holds_the_identifier(self):
        stub = self.Stub({5: {}}, {700: [9]})
        self.assertEqual(self.reach(stub, 5, 'ImportedGeometries', 700), {9})
        self.assertEqual(stub.followed, {(5, 'ImportedGeometries')})

    def test_not_followed(self):
        # Two objects share the identifier.
        self.assertEqual(self.reach(self.Stub({5: {}}, {700: [9, 11]}), 5, 'f', 700), set())
        # The identifier is its own.
        self.assertEqual(self.reach(self.Stub({5: {}}, {700: [5]}), 5, 'f', 700), set())
        # The field has a link, even one that leads nowhere.
        self.assertEqual(self.reach(self.Stub({5: {'f': []}}, {700: [9]}), 5, 'f', 700), set())
        # The target is known.
        stub = self.Stub({5: {}}, {700: [9]})
        stub.found = {3}
        self.assertEqual(self.reach(stub, 5, 'f', 700), {3})
        self.assertEqual(stub.followed, set())

    def test_the_record(self):
        record = json.loads((pending149.ROOT/'state/h170.json').read_text(encoding='ascii'))
        for group in record['native_pairs'].values():
            self.assertEqual(group['exact_before'], group['exact_after'])
            self.assertEqual(group['marks_beyond_catia_before'], group['marks_beyond_catia_after'])
        public = record['public_edits']
        self.assertEqual((public['pass_every_check_before'], public['pass_every_check_after']), (995, 1026))
        self.assertEqual((public['parts_before'], public['parts_after']), (372, 383))
        checker = record['second_checker_audit165']
        self.assertEqual((checker['default']['not_confirmed'], checker['with_follow']['not_confirmed']), (0, 42))

    def test_the_plate_needs_none(self):
        part = pending149.Part((pending149.ROOT/'examples/native/K5_13.CATPart').read_bytes())
        radius = [i for i, row in part.rows.items() if row.role == 'Radius' and not part.unset(i)]
        self.assertEqual(len(radius), 1)
        cleared, stale = pending149.plan(part, set(radius))
        self.assertEqual((len(cleared), len(stale)), (14, 9))
        # Asked to follow, the plan of the plate is the same: no reference of it lacks a link.
        again = pending149.plan(part, set(radius), follow=True)
        self.assertEqual((set(again[0]), again[1], part.followed), (set(cleared), stale, set()))


if __name__ == '__main__':
    main()
