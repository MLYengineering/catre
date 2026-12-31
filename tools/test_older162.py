"""H-162: the reader of the older specification form, on streams built here and on the record."""
import json
import os
from pathlib import Path
import struct
from unittest import SkipTest, TestCase, main

from tools import older162
from tools.older162 import Reader, Stop


def number(n):
    if n < 80:
        return bytes([0x81+n])
    if n < 20*256:
        return bytes([0xd1+n//256, n % 256])
    return b'\x80'+struct.pack('<I', n)


def name(text):
    return bytes([len(text)+1])+text.encode('ascii')


def stream(version, open_input=False, stale=False, end=True):
    """Three objects in the older form as the given version writes it: manager, part, one length."""
    close = b'\xfe' if version >= older162.CLOSED_FROM else b''

    def header(lead, role, flag, serial):
        numbers = number(4000)+number(70000)+(number(70001) if version >= older162.THREE_FROM else b'')
        wide = b'\x00' if version >= older162.WIDE_FROM else b''
        names = number(0) if version >= older162.NAMES_FROM else b''
        return (bytes([lead])+role+numbers+b'\x80'+struct.pack('<I', 0x5a000000+serial)+b'\x00'+bytes([flag])+wide
                + b'\xea'+struct.pack('<I', serial)+names)

    out = b'SPEC'+number(version)+number(1)+number(3)
    out += (header(0, name('catalogManager'), 0, 1)+b'\x81'+name('catalogLinks')+number(5)+b'\xe8\xe0\x18\x01'
            + number(1)+b'\x81'+number(1)+b'\xe8\x01\x6f'+b'\xfe')
    marker = 0xc4 if open_input else 0xd4
    out += (header(0, name('Part1'), older162.STALE if stale else 0, 2)+b'\xe5'+struct.pack('<I', 46)+bytes(46)+number(5)
            + name('CurrentFeature')+number(9)+bytes([0xe8, marker, 0x17, 0x01, 0xfe])+close
            + name('Count')+number(0)+b'\xe8\xc0\x1c\x01'+number(7)+close
            + name('Points')+number(0)+b'\xe8\xe4\x07\x01'+number(2)+b'\x81\xe6'+struct.pack('<d', 1.5)+b'\xe8'+close
            + b'\xfe')
    unit = number(1) if version >= older162.UNIT_FROM else b''
    out += (header(2, b'\x39', 0, 3)+b'\xfd'+number(2)+b'\xfe'
            + number(3)+b'\x96'+unit+name('LENGTH')+b'\xe6'+struct.pack('<d', 20.0))
    return out+(older162.END if end else b'')


VERSIONS = (8, 11, 12, 13, 14, 16, 19, 24)


class GrammarTests(TestCase):
    def test_every_version_reads_back(self):
        for version in VERSIONS:
            reader = Reader(stream(version)).read()
            self.assertEqual((reader.version, reader.count, len(reader.objects)), (version, 3, 3), version)
            manager, part, length = reader.objects
            self.assertEqual([o['role'] for o in reader.objects], ['catalogManager', 'Part1', 'Points'])
            self.assertEqual(manager['fields'][0]['value'], [(1, '')])
            self.assertEqual([(f['name'], f['value']) for f in part['fields']],
                             [('CurrentFeature', None), ('Count', 7), ('Points', [1.5, None])])
            self.assertEqual(part['kind'], length['kind'])
            self.assertEqual(older162.scalars(reader), [dict(serial=3, role='Points', magnitude='LENGTH', value=20.0,
                                                             value_at=length['value_at'], stale=False)])
            # The value stands where the reader says.
            self.assertEqual(struct.unpack_from('<d', reader.b, length['value_at']+1)[0], 20.0)

    def test_a_stream_of_one_version_does_not_read_as_another(self):
        made = bytearray(stream(20))
        for wrong in (11, 13, 18):
            made[4] = 0x81+wrong
            with self.assertRaises(Stop):
                Reader(bytes(made)).read()

    def test_malformed_streams_are_refused(self):
        whole = stream(20)
        for cut in (len(whole)-2, len(whole)-9, 60):
            with self.assertRaises(Stop):
                Reader(whole[:cut]).read()
        with self.assertRaises(Stop) as caught:
            Reader(stream(20, end=False)).read()
        self.assertEqual(caught.exception.why, 'no end of the objects')
        with self.assertRaises(Stop):
            Reader(b'OSMX'+whole[4:]).read()

    def test_the_stale_bit_and_an_open_input(self):
        calm = Reader(stream(20)).read()
        self.assertEqual(older162.marks(calm), {})
        pending = Reader(stream(20, open_input=True, stale=True)).read()
        self.assertEqual(older162.open_inputs(pending.objects[1]), ['CurrentFeature'])
        self.assertEqual(older162.marks(pending), dict(objects_with_an_open_input=1, of_them_stale=1))
        missed = Reader(stream(20, open_input=True)).read()
        self.assertEqual(older162.marks(missed), dict(objects_with_an_open_input=1, not_stale_otherwise=1))


class RecordTests(TestCase):
    def setUp(self):
        self.record = json.loads(older162.RECORD.read_text(encoding='ascii'))

    def test_the_survey(self):
        found = self.record['survey']['all']
        self.assertEqual((found['parts'], found['read'], found['objects']), (263, 245, 34920))
        self.assertEqual((found['lengths_and_angles_set'], found['parts_with_a_set_length_or_angle']), (2058, 223))
        self.assertEqual((found['objects_with_an_open_input'], found['of_them_stale'],
                          found['not_stale_with_only_a_feature_list_open']), (652, 613, 39))
        self.assertNotIn('not_stale_otherwise', found)
        self.assertEqual(sum(self.record['survey']['not_read'].values()), 263-245)

    def test_one_counter_runs_through_all_forms(self):
        rows = self.record['version_by_form_and_release']
        ranges = {}
        for form, version, release, parts in rows:
            low, high = ranges.get(form, (version, version))
            ranges[form] = min(low, version), max(high, version)
        self.assertEqual(ranges, dict(SPEC=(8, 21), OSMN=(22, 24), OSMB=(24, 26), OSMX=(28, 38)))


class LocalTests(TestCase):
    def test_the_public_parts(self):
        folder = os.environ.get('CATRE_PUBLIC98')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_PUBLIC98 is not set')
        record = json.loads(older162.RECORD.read_text(encoding='ascii'))
        self.assertEqual(older162.survey(folder), record['survey'])


if __name__ == '__main__':
    main()
