"""H-194: the rows of a feature as a recipe. Shipped parts stand in for native ones, the record for the corpus."""
import json
from pathlib import Path
from unittest import TestCase, main, skipUnless

from tools import corpus187, recipes194 as R, rows187

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
RECORD = json.loads(R.RECORD.read_text())
ALWAYS = ('reference', 'plane or surface', 'driven limits', 'mirrored extent', 'thin', 'axis', 'turn', 'hole kind', 'hole driven',
          'hole depth', 'countersink', 'chamfer mode', 'full turn', 'user count', 'thread side', 'one body', 'owned list')


def groups(raw):
    return R.groups(R.rows_of(R.spec_of(raw))[0])


def with_value(raw, kind, role_path, value):
    """The specification with one enumerated integer of a feature written anew, a single byte."""
    spec = R.spec_of(raw)
    g = next(g for g in groups(raw) if g.head.kind == kind)
    doc = rows187.Spec(spec)
    for i in range(len(doc.spans)):
        o = doc.row(i)[0]
        if o.get('serial') == g.row(role_path).serial:
            at = o['value_at']
            return spec[:at]+bytes((0x81+value,))+spec[at+1:]


class GroupTests(TestCase):
    def test_every_row_of_a_pad_has_a_path(self):
        pad, pocket = groups(PLATE)
        self.assertEqual((pad.head.kind, pocket.head.kind), ('Pad', 'Pocket'))
        for path in ('.EndLimit.Length', '.StartLimit.Type', '.Profile', '.Direction', '.SymRel', '.ResultOUT', 'drives .EndLimit.Length'):
            self.assertIn(path, pad.at)
        self.assertEqual(len(pad.at), len(pad.rows))
        self.assertEqual(pad.label(pad.link('ResultIN')), 'unset')
        self.assertEqual(pocket.label(pocket.link('ResultIN')), '<solid feature>!ResultOUT')

    def test_the_form_does_not_know_the_part(self):
        a, b = groups(PLATE)[0], groups(HOLED)[0]
        self.assertNotEqual(sorted(a.rows), sorted(groups(PLATE)[1].rows))
        self.assertEqual(a.form(), b.form())
        self.assertNotEqual(a.form(), groups(PLATE)[1].form())

    def test_short_reals_are_numbers(self):
        pad = groups(PLATE)[0]
        self.assertEqual((pad.value('.ThickThin1'), pad.value('.ThickThin2')), (1.0, 0.0))

    def test_an_algorithm_configuration_is_a_list_of_versions(self):
        self.assertEqual([v for _, v in R.algorithm(groups(PLATE)[0].field('_AlgorithmConfiguration'))], [10, 4074, 6])
        with self.assertRaises(ValueError):
            R.algorithm(bytes(40))


class CheckTests(TestCase):
    def test_shipped_pads_and_pockets_are_as_in_public_parts(self):
        seen = 0
        for path in sorted(ROOT.glob('examples/*/*.CATPart')):
            for _, kind, found in R.check(path.read_bytes()):
                if kind in ('Pad', 'Pocket'):
                    seen += 1
                    self.assertEqual(found, [], path.name)
        self.assertGreater(seen, 20)

    def test_shipped_holes_lack_a_row_that_every_public_hole_has(self):
        found = [f for _, kind, f in R.check(HOLED) if kind == 'Hole'][0]
        self.assertIn(('missing', '.StartLimit.OffsetFromSurface', '', 'a row LENGTH that is always there'), found)
        self.assertIn('hole bottom', [name for what, _, name, _ in found if what == 'rule'])

    def test_a_limit_type_alone_does_not_make_up_to_last(self):
        """The counterexample: a writer that changes the type and nothing else."""
        changed = with_value(PLATE, 'Pocket', '.EndLimit.Type', 3)
        self.assertEqual(groups(changed)[1].value('.EndLimit.Type'), 3)
        found = [f for _, kind, f in R.check(changed) if kind == 'Pocket'][0]
        self.assertEqual([name for what, _, name, _ in found if what == 'rule'], ['offset row', 'driven limits'])
        found = [f for _, kind, f in R.check(with_value(PLATE, 'Pocket', '.EndLimit.Type', 4)) if kind == 'Pocket'][0]
        self.assertIn('reference', [name for what, _, name, _ in found if what == 'rule'])

    def test_a_mirrored_extent_needs_its_source(self):
        changed = with_value(PLATE, 'Pad', '.SymRel.Components[0]', 2)
        self.assertIn('mirrored extent', R.broken(groups(changed)[0]))

    def test_a_row_or_a_field_that_is_gone_is_seen(self):
        pad = groups(PLATE)[0]
        recipe = RECORD['recipes']['Pad']
        self.assertEqual(R.compare(pad, recipe), [])
        gone = pad.row('.StartLimit')
        del pad.rows[gone.serial], pad.at['.StartLimit']
        self.assertIn(('missing', '.StartLimit', '', 'a row Limit that is always there'), R.compare(pad, recipe))
        pad = groups(PLATE)[0]
        pad.head.fields[:] = [f for f in pad.head.fields if f.name != 'SymRel']
        self.assertIn(('missing', 'the feature', 'SymRel', 'a field that is always there'), R.compare(pad, recipe))

    def test_a_recipe_can_be_learned_and_asked(self):
        taught = [(g, (n, n), 'R21') for n, raw in enumerate((PLATE, HOLED, PLATE)) for g in groups(raw) if g.head.kind == 'Pad']
        recipe = R.learn(taught)['Pad'].plain()
        self.assertEqual((recipe['seen'], recipe['most_common']['forms']), ([3, 3, 3], 1))
        self.assertEqual(R.compare(groups(HOLED)[0], recipe), [])


class SideTests(TestCase):
    def test_the_stored_solid_shows_the_side(self):
        self.assertEqual(R.sides(PLATE), [('Pad', 'EndLimit', 0, True, False), ('Pocket', 'EndLimit', 0, True, False)])

    def test_a_part_without_a_solid_shows_none(self):
        self.assertEqual(R.sides((ROOT/'examples/ablate/A8_no_solid.CATPart').read_bytes()), [])


class RecordTests(TestCase):
    def test_every_kind_has_a_recipe_and_can_be_shown(self):
        self.assertEqual(set(RECORD['recipes']), set(R.KINDS))
        self.assertEqual(R.show(record=RECORD).count('\n'), len(R.KINDS))
        for kind in R.KINDS:
            text = R.show(kind, RECORD)
            self.assertIn(f'{kind}: ', text)
            self.assertNotIn('<outside>', text)

    def test_nothing_stands_on_fewer_than_three_producers(self):
        for r in list(RECORD['recipes'].values())+list(RECORD['bodies'].values()):
            for path, e in r['rows'].items():
                self.assertGreaterEqual(e['seen'][2], R.ENOUGH)
                for name, f in e['fields'].items():
                    self.assertGreaterEqual(f['seen'][2], R.ENOUGH, (path, name))
            self.assertLessEqual({x['row'] for x in r['most_common']['rows']}, set(r['rows']))

    def test_rules_add_up_and_the_strict_ones_have_no_exception(self):
        self.assertEqual(set(RECORD['rules']), {name for name, *_ in R.RULES})
        for name, m in RECORD['rules'].items():
            self.assertEqual(m['keeps'][0]+m['breaks'][0], m['of'][0], name)
        for name in ALWAYS:
            self.assertEqual(RECORD['rules'][name]['breaks'], [0, 0, 0], name)
            self.assertGreater(RECORD['rules'][name]['of'][0], 0, name)

    def test_reach_grows_with_each_kind(self):
        curve = RECORD['reach']['kinds_by_designs']
        self.assertEqual([c for _, _, c in curve], sorted(c for _, _, c in curve))
        self.assertEqual(curve[-1][2], RECORD['reach']['bodies_hold_only']['kinds_with_a_recipe'][1])
        self.assertLessEqual(curve[-1][2], RECORD['reach']['designs_with_a_solid_feature'][1])

    def test_one_code_per_kind(self):
        """The codes agree with those the repository wrote with before (catre.spec_stream)."""
        from catre.spec_stream import TYPES
        codes = RECORD['type_codes']
        self.assertTrue(all(c['other_codes'] == 0 for c in codes.values()))
        both = [k for k in codes if k in TYPES]
        self.assertGreater(len(both), 15)
        for kind in both:
            self.assertEqual(codes[kind]['code'], TYPES[kind][1], kind)

    def test_json_survives(self):
        self.assertEqual(json.loads(R.tight(RECORD)), RECORD)


@skipUnless((corpus187.SPEC/'corpus.json').exists(), 'the local index is not here')
class CorpusTests(TestCase):
    def test_strict_rules_hold_on_a_sample(self):
        held = corpus187.parts({'R20', 'R21', 'R28'}, most=200_000)
        found = []
        for key in sorted(held)[::60]:
            _, got, _, _ = R._read(key)
            found += [(g, (held[key]['design_number'], held[key]['producer'])) for g in got or [] if not isinstance(g, tuple)]
        self.assertGreater(len(found), 100)
        rules = R.measure(found)
        for name in ALWAYS:
            self.assertEqual(rules[name]['breaks'], [0, 0, 0], name)


if __name__ == '__main__':
    main()
