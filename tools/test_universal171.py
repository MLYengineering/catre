"""H-171: one interface over the readers and writers. Everything here runs on shipped or built parts."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from unittest import TestCase, main

from catre import editor, universal
from catre.check_document import read_regions
from catre.universal import Refused
from tools.test_elder167 import container, split

ROOT = Path(__file__).resolve().parents[1]
PLATE = ROOT/'examples/native/K5_13.CATPart'
RADIUS = 'Part1\\PartBody\\Sketch_Circle\\Radius.5\\Radius'
PAD = 'Part1\\PartBody\\Pad_Block\\FirstLimit\\Length'
DEPTH = 'Part1\\PartBody\\Pocket_Circle\\FirstLimit\\Depth'


class OpenTests(TestCase):
    def test_what_a_part_is(self):
        part = universal.open(PLATE)
        self.assertEqual((part.form, part.version, part.release, part.family), ('framed', 35, 'V5R21 SP0', 'K5.13'))
        by = {p.name: p for p in part.parameters}
        self.assertEqual(len(by), 9)
        self.assertEqual((by[RADIUS].value, by[RADIUS].unit, by[RADIUS].routes, by[RADIUS].key),
                         (15.0, 'mm', ('regenerate', 'pending'), 'pocket.radius'))
        # The pad height is no dimension of this family. It can only be marked as pending.
        self.assertEqual((by[PAD].routes, by[PAD].key), (('pending',), None))
        unset = by['Part1\\PartBody\\Pad_Block\\SecondLimit\\Length']
        self.assertEqual((unset.value, unset.routes, unset.reason), (0.0, (), 'compact real has no fixed-width edit slot'))
        self.assertEqual(part.describe()['parameters'][0]['name_from'], 'catia')

    def test_every_dimension_of_every_family_has_one_named_parameter(self):
        halves = {}
        for family, relative in universal.TEMPLATES.items():
            part = universal.open(ROOT/relative)
            self.assertEqual(part.family, family)
            driven = {p.key: p for p in part.parameters if p.key}
            self.assertEqual(set(driven), set(editor.inspect(part.raw)['editable_mm']), family)
            self.assertTrue(all(p.name and 'regenerate' in p.routes for p in driven.values()), family)
            halves.update({(family, k): p.name.split('\\')[-1] for k, p in driven.items() if p.factor == 0.5})
        # A diameter of the editor is a radius in CATIA.
        self.assertEqual(halves, {('K19', 'pocket.diameter'): 'Radius', ('K20', 'pocket.diameter'): 'Radius'})

    def test_names(self):
        part = universal.open(PLATE)
        self.assertIs(part.find('pocket.radius'), part.find(RADIUS))
        self.assertIs(part.find('Radius'), part.find(RADIUS))
        # Two names end in Length. Only the first has a full-width value.
        self.assertEqual(part.find('Length').name, PAD)
        with self.assertRaises(Refused):
            part.find('ThickThin')
        self.assertEqual(part['Depth'], 10.0)
        # The id is always there. A name is not, in a part of another origin.
        radius = part.find(RADIUS)
        self.assertEqual((radius.id, part.find(radius.id), part.find(radius.serial)), (f'#{radius.serial}', radius, radius))
        with self.assertRaises(Refused):
            part.find('#99999')
        self.assertEqual(part.feature('Pocket_Circle').depth, 10.0)
        self.assertEqual(part.feature('Pad_Block').firstlimit_length, 16.0)
        with self.assertRaises(Refused):
            part.feature('Pad_Nothing')

    def test_not_a_part(self):
        for wrong in (b'', b'not a part', 5):
            with self.assertRaises(Refused):
                universal.open(wrong) if isinstance(wrong, bytes) else universal.Part(wrong)


class ChangeTests(TestCase):
    def test_regenerated_by_catias_name(self):
        part = universal.open(PLATE)
        part.set(RADIUS, 18)
        raw, report = part.to_bytes()
        self.assertEqual(report['state'], 'complete and up to date')
        self.assertEqual([(c['route'], c['dimension'], c['old'], c['new']) for c in report['changes']],
                         [('regenerate', 'pocket.radius', 15.0, 18.0)])
        self.assertEqual(editor.inspect(raw)['editable_mm'], {'pocket.radius': 18.0, 'pocket.depth': 10.0})
        self.assertEqual(list(report['evidence']), ['regenerate'])
        self.assertIs(report['catia_tested'], False)
        # The solid was rebuilt, and the opened part is untouched.
        self.assertNotEqual(read_regions(raw)[20].payload, read_regions(part.raw)[20].payload)
        self.assertEqual(part.raw, PLATE.read_bytes())

    def test_a_radius_where_the_editor_holds_a_diameter(self):
        part = universal.open(ROOT/universal.TEMPLATES['K19'])
        part.set('Sketch_Circle\\Radius.9\\Radius', 16)
        self.assertEqual(editor.inspect(part.to_bytes()[0])['editable_mm']['pocket.diameter'], 32.0)

    def test_pending_where_nothing_regenerates(self):
        part = universal.open(PLATE)
        part.feature('Pad_Block').length = 20
        raw, report = part.to_bytes()
        self.assertEqual(report['changes'][0]['route'], 'pending')
        self.assertIn('pending', report['state'])
        self.assertTrue(all(v is not False for v in report['checks'].values()))
        self.assertIs(report['checks']['confirmed_byte_for_byte_by_the_second_reader'], True)
        self.assertGreaterEqual(sum(v is True for v in report['checks'].values()), 16)
        # Solid and display keep their bytes. The specification holds the new value.
        a, b = read_regions(part.raw), read_regions(raw)
        self.assertEqual((a[20].payload, a[36].payload), (b[20].payload, b[36].payload))
        self.assertEqual(universal.open(raw)[PAD], 20.0)
        self.assertEqual(universal.open(raw).find(PAD).reason, 'part is already pending')

    def test_pending_on_request(self):
        part = universal.open(PLATE)
        part.set(RADIUS, 18, route='pending')
        raw, report = part.to_bytes()
        self.assertEqual(report['changes'][0]['route'], 'pending')
        self.assertEqual(read_regions(raw)[20].payload, read_regions(part.raw)[20].payload)

    def test_both_routes_in_one_save(self):
        part = universal.open(PLATE)
        part.set(DEPTH, 12).set(PAD, 20)
        raw, report = part.to_bytes()
        self.assertEqual([c['route'] for c in report['changes']], ['regenerate', 'pending'])
        self.assertEqual(sorted(report['evidence']), ['pending', 'regenerate'])
        again = universal.open(raw)
        self.assertEqual((again[DEPTH], again[PAD]), (12.0, 20.0))

    def test_two_pending_changes(self):
        part = universal.open(ROOT/universal.TEMPLATES['K20'])
        part.set('hole.offset_x', 50, route='pending').set('hole.offset_y', 20, route='pending')
        raw, report = part.to_bytes()
        self.assertTrue(all(report['checks'].values()))
        again = universal.open(raw)
        self.assertEqual((again.find('Offset.10\\Offset').value, again.find('Offset.11\\Offset').value), (50.0, 20.0))

    def test_refusals(self):
        part = universal.open(PLATE)
        for name, value, route in ((RADIUS, 15, 'auto'), ('Pad_Block\\SecondLimit\\Length', 5, 'auto'),
                                   (PAD, 20, 'regenerate'), (RADIUS, float('nan'), 'auto'), (RADIUS, 'wide', 'auto'),
                                   ('Nothing', 1, 'auto')):
            with self.assertRaises(Refused, msg=name):
                part.set(name, value, route)
        with self.assertRaises(Refused):
            part.to_bytes()
        part.set(RADIUS, 18)
        with self.assertRaises(Refused):
            part.set(RADIUS, 19)
        # A depth through the plate is refused by the regenerating editor, and the reason is passed on.
        deep = universal.open(PLATE).set(DEPTH, 40)
        with self.assertRaises(Refused) as caught:
            deep.to_bytes()
        self.assertIn('blind pocket required', str(caught.exception))

    def test_save_writes_a_new_file_only(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/'Edited.CATPart'
            report = universal.open(PLATE).set(RADIUS, 18).save(target)
            self.assertEqual(report['bytes'], target.stat().st_size)
            self.assertEqual(universal.open(target)[RADIUS], 18.0)
            with self.assertRaises(Refused):
                universal.open(PLATE).set(RADIUS, 17).save(target)


class NewTests(TestCase):
    def test_families(self):
        found = universal.families()
        self.assertEqual(sorted(found), sorted(universal.TEMPLATES))
        self.assertEqual(found['K20']['dimensions_mm'], {'pad.height': 25.0, 'pocket.diameter': 30.0, 'pocket.depth': 10.0,
                                                         'hole.diameter': 10.0, 'hole.offset_x': 55.0, 'hole.offset_y': 25.0})

    def test_a_new_part(self):
        wanted = {'pad.height': 30.0, 'pocket.diameter': 40.0, 'pocket.depth': 12.0, 'hole.diameter': 8.0,
                  'hole.offset_x': 50.0, 'hole.offset_y': 22.0}
        part = universal.new('K20', pad_height=30, pocket_diameter=40, pocket_depth=12, hole_diameter=8,
                             hole_offset_x=50, hole_offset_y=22)
        self.assertEqual((part.family, part.created['dimensions_mm']), ('K20', wanted))
        self.assertEqual(part.find('Pad_Block\\FirstLimit\\Length').value, 30.0)
        # It can be changed like any other.
        part.set('hole.diameter', 9)
        self.assertEqual(editor.inspect(part.to_bytes()[0])['editable_mm']['hole.diameter'], 9.0)

    def test_the_default_is_a_part_of_its_own(self):
        part = universal.new('K5.13')
        self.assertNotEqual(part.raw, PLATE.read_bytes())
        self.assertEqual(part.created['dimensions_mm'], {'pocket.radius': 15.0, 'pocket.depth': 10.0})
        self.assertEqual(universal.new('K5.13', {'pocket.radius': 12})['Radius'], 12.0)

    def test_refusals(self):
        for call in (lambda: universal.new('K99'), lambda: universal.new('K5.13', pocket_width=3),
                     lambda: universal.new('K5.13', pocket_depth=40), lambda: universal.new('K5.13', pocket_radius='big')):
            with self.assertRaises(Refused):
                call()


class OlderTests(TestCase):
    """A part in the form before R18, built in tools.test_elder167."""
    def test_open_change_and_report(self):
        part = universal.open(container(), _split=split)
        self.assertEqual((part.form, part.version, part.family), ('older', 19, None))
        only, = part.parameters
        self.assertEqual((only.name, only.value, only.routes, only.name_from), ('Part1\\Points', 20.0, ('pending',), 'stored'))
        part.set('Points', 26)
        raw, report = part.to_bytes()
        self.assertEqual(list(report['evidence']), ['pending, older form'])
        self.assertIn('Never shown to CATIA', report['evidence']['pending, older form']['native'])
        self.assertTrue(all(v is not False for v in report['checks'].values()))
        self.assertEqual(universal.open(raw, _split=split)['Points'], 26.0)


class ComposeTests(TestCase):
    def test_free_composition_is_refused_where_the_generator_is_absent(self):
        try:
            from catre import generator  # noqa: F401
        except ImportError:
            with self.assertRaises(Refused):
                universal.compose(180, 110, 20)
        else:
            part = universal.built(universal.compose(180, 110, 20).pocket(15, 10))
            self.assertEqual(part.find('Pad_Block\\FirstLimit\\Length').value, 20.0)


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads((ROOT/'state/h171.json').read_text(encoding='ascii'))
        self.assertEqual(record['shipped']['dimensions'], record['shipped']['dimensions_with_one_named_parameter'])
        framed, older = record['public_parts']['framed'], record['public_parts']['older']
        self.assertEqual((framed['opened'], framed['parameters read'], framed['changed, checked and read back']), (977, 903, 370))
        self.assertEqual(framed['confirmed by the second reader'], 370)
        self.assertEqual((older['opened'], older['parameters read'], older['changed, checked and read back']), (263, 229, 176))
        # Names are no address in a part of another origin: most are missing or shared.
        self.assertEqual((framed['lengths and angles'], framed['with a name that no other parameter of the part has']),
                         (30406, 10962))


class CommandTests(TestCase):
    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = universal.main(list(argv))
        return code, json.loads(out.getvalue())

    def test_show_new_and_set(self):
        self.assertEqual(sorted(self.run_main('families')[1]), sorted(universal.TEMPLATES))
        code, shown = self.run_main('show', str(PLATE))
        self.assertEqual((code, shown['family'], len(shown['parameters'])), (0, 'K5.13', 9))
        with tempfile.TemporaryDirectory() as folder:
            fresh, edited = Path(folder)/'New.CATPart', Path(folder)/'Edited.CATPart'
            code, made = self.run_main('new', 'K5.13', str(fresh), 'pocket.radius=12')
            self.assertEqual((code, made['dimensions_mm']['pocket.radius']), (0, 12.0))
            code, report = self.run_main('set', str(fresh), str(edited), 'Radius=14', '#29=18')
            self.assertEqual([(c['route'], c['name'].split('\\')[-1]) for c in report['changes']],
                             [('regenerate', 'Radius'), ('pending', 'Length')])
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                universal.main(['set', str(fresh), str(edited), 'Radius=13'])


if __name__ == '__main__':
    main()
