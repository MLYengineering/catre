"""CC0 control and synthetic logical streams. No CATPart edits."""
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
import struct
import unittest

from catre import scope
from tools import faces215, names190, roots227 as m


RAW = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
REPORT = m.dev209.stream(RAW, 'CATMFBRP')
FEATURE = m.Feature(13, 47, tuple(range(48, 54)), True, 'compact', 19, (246,), False)
DEST = m.Destination(26, 354, 353, 0, (1797670001, 19000),
                     (-70.1, 70.1, -40.1, 40.1, -.1, 16.1), b'\xea\x0f')


class FirstSolid(unittest.TestCase):
    def setUp(self):
        self.x = m.Part(RAW)
        self.rows = m.report_rows(REPORT)

    def test_from_declared_inputs(self):
        row, group = m.encode(FEATURE, DEST)
        self.assertEqual(self.rows[54], row)
        old = self.x.records[354]
        self.assertEqual(self.x.cgm[old.start:old.end], group)
        obs = m.compare(self.x, self.rows, 25)
        self.assertTrue(obs['both_exact'] and obs['supplied_box'])
        self.assertFalse(obs['row_from_feature'] or obs['group_from_feature'])

    def test_relocate_without_moving_later_tags(self):
        # A fresh compact group tag in the gap before the next allocation.
        row, group = m.encode(FEATURE, replace(DEST, group=355, stamp=(101, 202), shown=1))
        report = REPORT.replace(self.rows[54], row, 1)
        scopes, _, _ = scope.read_graph(report)
        self.assertEqual((scopes[54].body, scopes[54].stamp, scopes[54].flag), (355, (101, 202), 1))
        past = names190.history(report)
        self.assertEqual(past['results'][54]['sources'], [47])
        self.assertEqual(faces215.tags(report, past)[54][0][1], 355)
        old, cgm = self.x.records[354], self.x.cgm
        self.assertEqual(cgm[old.end+4], 4*34+1)
        moved = cgm[:old.start]+group+cgm[old.end:old.end+4]+bytes([4*33+1])+cgm[old.end+5:]
        family, records, _ = faces215.book(moved, 'R21')
        self.assertEqual(records.keys()-{355}, self.x.records.keys()-{354})
        paths = faces215.roster(moved, family, records, 355)
        self.assertEqual([p[1:] for p in paths], [f['path'][1:] for f in self.x.stage(25)['faces']])
        # Copying the old relative reference silently changes the volume tag.
        bad = moved[:old.payload+1]+cgm[old.payload+1:old.payload+3]+moved[old.payload+3:]
        with self.assertRaises(ValueError):
            faces215.roster(bad, family, records, 355)

    @unittest.skipUnless(find_spec('tools.brep206'), 'optional H-206 cross-check')
    def test_geometry_before_and_after_move(self):
        from tools import brep206 as geo
        obs = m.compare(self.x, self.rows, 25, geo)
        self.assertTrue(obs['measured_exact'])
        self.assertFalse(obs['tighter_exact'])
        _, group = m.encode(FEATURE, replace(DEST, group=355))
        old, cgm = self.x.records[354], self.x.cgm
        moved = cgm[:old.start]+group+cgm[old.end:old.end+4]+bytes([133])+cgm[old.end+5:]
        for data, tag in [(cgm, 354), (moved, 355)]:
            book = geo.walk(data)
            volumes, _ = geo.refs(book.get(tag, geo.BODY))
            self.assertEqual(volumes, [246])
            h = geo.shape(book, geo.solid(book, volumes[0]))
            self.assertFalse(geo.check(h, book))
            self.assertAlmostEqual(geo.summary(h, book)['volume_mm3'], 179200)

    def test_wrong_order_survives_face_set(self):
        start = scope.read_graph(REPORT)[0][54].offset+10+20
        bad = REPORT[:start]+struct.pack('<II', 49, 48)+REPORT[start+8:]
        self.x.past = names190.history(bad)
        self.assertEqual(m.s.signature(self.x.stage(25)), m.s.signature(self.x.output(25)))
        result = m.compare(self.x, m.report_rows(bad), 25)
        self.assertFalse(result['row_exact'])
        self.assertTrue(result['group_exact'])

    def test_absence_never_allocates(self):
        self.x.part.results_of[26].clear()
        with self.assertRaisesRegex(ValueError, 'serial_index'):
            m.compare(self.x, self.rows, 25)
        self.x.past['results'].pop(54)
        self.rows.pop(54)
        self.x.past['cells'][54] = {}
        self.assertEqual(m.compare(self.x, self.rows, 25), dict(missing=True, occupied=True))

    def test_unrelated_feature(self):
        self.x.part.rows[25][1]['links']['ResultIN'] = (10, 'ResultOUT')
        with self.assertRaisesRegex(ValueError, 'not_first'):
            m.compare(self.x, self.rows, 25)

    def test_history_variants(self):
        for v in (10, 11, 12, 13):
            for present in (False, True):
                row, _ = m.encode(replace(FEATURE, version=v, has_inputs=present), DEST)
                report = struct.pack('<HBII', v, 1, 54, 1)+row+bytes(4)
                parsed = m.s.unbuilt193.history(report)[26][0]
                self.assertEqual(parsed['key'], 54)
                self.assertEqual(parsed['nodes'], FEATURE.members)
                self.assertEqual(parsed['inputs'], (47,) if v >= 12 and present else ())

    def test_multi_volume_absolute_order(self):
        for family, short, size in [('E5', False, 13), ('AB', True, 8)]:
            f = replace(FEATURE, version=12, family=family, short_count=short, volumes=(256, 1, 65537))
            _, data = m.encode(f, replace(DEST, box=None))
            self.assertEqual(data[size:size+7], bytes.fromhex('83 10 01 81 28 01 01'))
            self.x.cgm, self.x.family = data, family
            self.x.records = {354: faces215.Record(m.s.CHAINS[family][0], 0, size, len(data))}
            self.assertEqual(m.group_data(self.x, 354), (f.volumes, short, None, DEST.terminal))

    def test_compact_reference_boundaries(self):
        for delta in (-65536, -256, -64, -63, -1, 1, 64, 65, 257, 65537):
            ref = m.reference(70000, 70000+delta, 'compact')
            self.assertEqual(m.cgm_check.decode_targets(70000, ref, 1), ([70000+delta], b''))

    def test_invalid_inputs(self):
        for change in (dict(members=(49, 48)), dict(volumes=(1, 1)), dict(volumes=(354,)),
                       dict(flags=3), dict(version=14), dict(volumes=())):
            with self.assertRaises(ValueError):
                m.encode(replace(FEATURE, **change), DEST)
        for change in (dict(previous=355), dict(terminal=b''), dict(shown=2),
                       dict(box=(float('nan'),)*6), dict(box=(1, 0)*3)):
            with self.assertRaises(ValueError):
                m.encode(FEATURE, replace(DEST, **change))

    def test_positional_mask(self):
        for value in (0, 127, 128, 255, 256, 65536, 65537, 2**24-1):
            token = m.absolute(value)
            self.assertEqual(m.journal210.token(token, 0), (value, len(token)))
        for value in (-1, 2**24):
            with self.assertRaises(ValueError):
                m.absolute(value)


@unittest.skipUnless(find_spec('scipy'), 'offline generator requires SciPy')
class Generated(unittest.TestCase):
    def test_from_dimensions_before_build(self):
        from catre import generator
        for w, length, h in [(122, 72, 18), (155.5, 95, 23.25), (168, 84.5, 31)]:
            for pocket in (False, True):
                with self.subTest(w=w, pocket=pocket):
                    uid = generator.Identity(1797670000+int(h), 39713)
                    box = (-w/2-.1, w/2+.1, -length/2-.1, length/2+.1, -.1, h+.1)
                    destination = replace(DEST, stamp=(uid.epoch+1, 19000), shown=int(not pocket), box=box)
                    row, group = m.encode(FEATURE, destination)
                    obj = generator.pad(w, length, h)
                    if pocket:
                        obj = obj.pocket(15, 10)
                    raw = obj.build(identity=uid)[0]
                    self.assertEqual(row, m.report_rows(m.dev209.stream(raw, 'CATMFBRP'))[54])
                    x = m.Part(raw)
                    rec = x.records[354]
                    self.assertEqual(group, x.cgm[rec.start:rec.end])
