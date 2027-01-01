"""H-181 · Read the rounded R21 wire from CGM records alone."""
from dataclasses import replace
from math import pi
from struct import pack
from unittest import TestCase

from catre import cgm_check, cgm_pad, results, section_wire
from catre.section_profile import Corner, indexed_ring


def profile(radii=(2., 2., 2., 2.), x=18.15, y=14.5):
    corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
    return indexed_ring([Corner(p, r) for p, r in zip(corners, radii, strict=True)])


def journal(ring):
    j = cgm_pad.base_journal()
    # A second unit XY plane lets us test identity at unchanged coordinates.
    cgm_pad.support(j, 'other', 0xee)
    section_wire.add_wire(j, ring)
    # cgm_stream uses this name for its last visible body. Here we only
    # present the sketch, with no solid or document envelope.
    j.ids['solid'] = j.ids['sketch']
    return j


def read(j):
    book = cgm_check.objects(results.cgm_stream(j, 0, bytes(16)))
    return section_wire.read_wire(book, j.ids['sketch'], j.ids['supportplane'])


def area(parts):
    chords = sum(s.start[0]*s.end[1]-s.start[1]*s.end[0] for s in parts)/2
    return chords + sum(s.radius**2*(pi/4-.5) for s in parts)


class SharedWire(TestCase):
    def test_radius_edit_on_one_corner(self):
        baseline = read(journal(profile()))
        edited = read(journal(profile((2.5, 2., 2., 2.))))
        self.assertEqual([i for i in range(8) if baseline[i] != edited[i]], [0, 1, 2])
        self.assertEqual(edited[1].center, (-18.15+2.5, -12.))
        self.assertEqual((edited[1].lo, edited[1].hi), (pi*2.5, 1.5*pi*2.5))
        self.assertEqual([s.lo/s.radius for s in baseline[1::2]], [pi, 1.5*pi, 0., pi/2])
        self.assertAlmostEqual(area(edited), 36.3*29-(1-pi/4)*(3*4+2.5**2))
        mirror = read(journal(profile((2., 2.5, 2., 2.))))
        self.assertAlmostEqual(area(edited), area(mirror))
        self.assertNotEqual(edited[1], mirror[1])

    def test_all_four_radii_can_differ(self):
        ring = profile((1., 3., 4., 7.), x=9., y=11.)
        parts = read(journal(ring))
        self.assertEqual([s.start for s in parts], ring['points'])
        self.assertEqual([s.end for s in parts], ring['points'][1:] + ring['points'][:1])
        self.assertEqual([s.radius for s in parts[1::2]], [1., 3., 4., 7.])
        self.assertAlmostEqual(area(parts), 18*22-(1-pi/4)*75)

    def test_bad_index_midpoint_or_junction(self):
        for field, value in (('via', (-16.15, -12.5)), ('start', 1.), ('end', 0)):
            ring = profile()
            ring['edges'][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                section_wire.segments(ring)
        ring = profile()
        ring['points'][0] = (-18., 12.5)
        with self.assertRaisesRegex(ValueError, 'axis-aligned'):
            section_wire.segments(ring)
        ring = profile()
        ring['edges'][0]['via'] = (-19., 0.)
        with self.assertRaisesRegex(ValueError, 'indexed ring'):
            section_wire.segments(ring)

    def test_refuse_stale_fields_and_detached_links(self):
        for name, changes in (
            ('skc1', lambda r: dict(data=pack('<d', -16.)+r.data[8:])),
            ('skc3', lambda r: dict(data=r.data[:-8]+pack('<d', 0.))),
            ('skc5', lambda r: dict(refs=('otherplane',))),
            ('skend1', lambda r: dict(data=pack('<d', 5.)+r.data[8:])),
            ('skpoint2', lambda r: dict(refs=('skstart2', 'skend3'))),
            ('skmap1', lambda r: dict(data=r.data[:-8]+pack('<d', 9.))),
            ('ske7', lambda r: dict(refs=('skv7', 'skv2', *r.refs[2:]))),
            ('wire', lambda r: dict(refs=r.refs[::-1])),
            ('sketch', lambda r: dict(data=r.data[:5]+bytes(24)+r.data[-2:])),
        ):
            j = journal(profile())
            i = next(i for i, row in enumerate(j.items) if row.name == name)
            j.items[i] = replace(j.items[i], **changes(j.items[i]))
            with self.subTest(name=name), self.assertRaises(ValueError):
                read(j)
