"""M5 · R21 feature groups, checked independently of the CGM backend."""
from dataclasses import replace
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from catre import feature_groups, hole_spec, pocket, spec_stream
from catre.check_document import read_regions
from catre.construct import Block, integer
from catre.feature_groups import compose
from catre.foundation import compact
from catre.graph import decode
from catre.product import Identity
from catre.synchro import links
from catre.through63 import Through


class Groups(TestCase):
    def setUp(self):
        self.uid = Identity(1797811200, 19001)
        self.block = Block(180, 100, 25)
        self.cut = pocket.Plate(self.block, 15, 10)
        self.hole = Through(-55, -25, 10)

    def test_existing_single_and_double_groups(self):
        for uid in (self.uid, replace(self.uid, line_id=8192)):
            args = dict(identity=uid.sketch)
            b = self.block
            self.assertEqual(compose(b, **args), spec_stream.generate(b, **args))
            self.assertEqual(compose(b, pocket=self.cut, **args),
                             pocket.make_spec(self.cut, radial=True, centered_base=True, **args))
            self.assertEqual(compose(b, hole=self.hole, **args),
                             hole_spec.make_spec((b, self.hole.section()), through=True, **args))

    def test_mixed_groups_match_archived_specifications(self):
        examples = Path(__file__).resolve().parents[1]/'examples/features'
        for positioned, name in ((False, 'K19_pocket_hole'), (True, 'K20_positioned')):
            expected = read_regions((examples/(name+'.CATPart')).read_bytes())[16].payload
            self.assertEqual(compose(self.block, pocket=self.cut, hole=self.hole,
                                     positioned=positioned, identity=self.uid.sketch), expected)

    def test_same_hole_rebinds_after_a_pocket(self):
        for cut, predecessor, first, type_id in ((None, 25, 53, 29), (self.cut, 62, 82, 33)):
            s = compose(self.block, pocket=cut, hole=self.hole, identity=self.uid.sketch)
            stream = spec_stream.parse(s)
            self.assertEqual(stream.kinds.index('HoleLimit')+1, type_id)
            bore, = (r for r in stream.rows if r.kind == 'Hole')
            fields = links(bore, stream.words)
            self.assertEqual(fields['Sketch'], first)
            self.assertEqual(fields['ResultIN'], (predecessor, 'ResultOUT'))
            result = stream.rows[predecessor]  # following Solid, one-based serials
            self.assertEqual(result.kind, 'Solid')
            self.assertEqual(decode(s, bore.offset, bore.end, stream.words).refs['ResultIN'],
                             decode(s, result.offset, result.end, stream.words).ident)

    def test_hole_cannot_keep_the_previous_pad_identifier(self):
        original = feature_groups.through_programs

        def stale(key, oid, *args, **kw):
            rows, fields, links = original(key, oid, *args, **kw)
            # Correct serial chain but the limit still names the Pad solid.
            fields[70] = tuple(x.replace(integer(oid(26)), integer(self.uid.line_id+49))
                               for x in fields[70])
            return rows, fields, links

        with patch.object(feature_groups, 'through_programs', stale):
            with self.assertRaisesRegex(ValueError, 'Hole limit predecessor'):
                compose(self.block, pocket=self.cut, hole=self.hole, identity=self.uid.sketch)

    def test_profile_cannot_keep_the_pad_sketch_id(self):
        original = feature_groups.pocket_rows

        def stale(ctx, **options):
            links = original(ctx, **options)
            old, new = integer(ctx.ident+39), integer(self.uid.line_id+39)
            return [row.replace(old, new) for row in links]

        with patch.object(feature_groups, 'pocket_rows', stale):
            with self.assertRaisesRegex(ValueError, 'profile sketch'):
                compose(self.block, pocket=self.cut, identity=self.uid.sketch)

    def repeated(self, diameter=10, *, bare=False):
        return compose(self.block, identity=self.uid.sketch, pocket=None if bare else self.cut,
                       positioned=True, hole=self.hole, second=Through(43, 21, diameter))

    def test_removing_pocket_rebinds_both_holes_and_keeps_ids(self):
        old, new = self.repeated(), self.repeated(bare=True)
        prior, stream = spec_stream.parse(old), spec_stream.parse(new)
        self.assertEqual((len(prior.rows), len(stream.rows)), (159, 132))
        self.assertEqual(feature_groups.read_holes(new), (self.hole, Through(43, 21, 10)))
        self.assertNotIn('Pocket', stream.words)
        self.assertEqual(stream.kinds.index('HoleLimit')+1, 29)
        self.assertEqual(spec_stream.ref(prior.words, 'VPGlobal'), b'\xfd')
        self.assertEqual(spec_stream.ref(stream.words, 'VPGlobal'), b'\xf4')
        for a, b in zip(prior.rows[81:], stream.rows[54:], strict=True):
            left = decode(old, a.offset, a.end, prior.words)
            right = decode(new, b.offset, b.end, stream.words)
            self.assertEqual((a.kind, a.role, left and left.ident),
                             (b.kind, b.role, right and right.ident))
        for sketch, profile, constraints in ((55, 79, [91, 93]), (94, 118, [130, 132])):
            self.assertEqual(links(stream.rows[sketch-1], stream.words)['_FtrList'][-2:], constraints)
            for private in (sketch, profile):
                self.assertEqual(stream.attrs[private-1], bytes.fromhex('82f48eea84c4ff00'))

    def test_removed_pocket_cannot_still_supply_the_first_hole_limit(self):
        payload = self.repeated(bare=True)
        row = spec_stream.parse(payload).rows[71]
        self.assertEqual(row.kind, 'SimpleLimit')
        offset = payload.index(integer(self.uid.line_id+49), row.offset, row.end)
        stale = integer(self.uid.line_id+83)
        with self.assertRaisesRegex(ValueError, 'Hole limit predecessor'):
            feature_groups.read_holes(payload[:offset]+stale+payload[offset+len(stale):])

    def test_either_survivor_keeps_its_own_group_after_compaction(self):
        def group(payload, offset):
            stream = spec_stream.parse(payload)
            for r in stream.rows[offset:offset+39]:
                n = decode(payload, r.offset, r.end, stream.words)
                yield r.kind, r.role, n and n.ident, n and n.alias, n and n.value

        holes = self.hole, Through(43, 21, 10)
        for pocket, prefix, previous in ((None, 54, 25), (self.cut, 81, 62)):
            args = dict(identity=self.uid.sketch, pocket=pocket, positioned=True)
            pair = compose(self.block, hole=holes[0], second=holes[1], **args)
            self.assertEqual(feature_groups.read_positioned(pair), (holes, 1))
            for slot, hole in enumerate(holes, 1):
                with self.subTest(pocket=bool(pocket), slot=slot):
                    raw = compose(self.block, hole=hole, slot=slot, **args)
                    self.assertEqual(feature_groups.read_positioned(raw), ((hole,), slot))
                    stream = spec_stream.parse(raw)
                    self.assertEqual(len(stream.rows), prefix+39)
                    self.assertEqual(list(group(raw, prefix)), list(group(pair, prefix+39*(slot-1))))
                    op, = (r for r in stream.rows if r.kind == 'Hole')
                    self.assertEqual(links(op, stream.words)['ResultIN'], (previous, 'ResultOUT'))
                    with self.assertRaises(ValueError):
                        feature_groups.read_holes(raw)

    def test_wrong_owner_at_identical_position(self):
        args = dict(identity=self.uid.sketch, hole=self.hole, positioned=True)
        first, second = [compose(self.block, **args, slot=i) for i in (1, 2)]
        self.assertEqual(feature_groups.read_positioned(first)[0], feature_groups.read_positioned(second)[0])
        self.assertNotEqual(first, second)
        stream = spec_stream.parse(second)
        for serial, alias in ((55, 'Position_Bore'), (66, 'Bore_Through')):
            row = stream.rows[serial-1]
            old = spec_stream.ref(stream.words, alias+'_2')
            new = spec_stream.ref(stream.words, alias)
            at = second.rindex(old, row.offset, row.end)
            with self.assertRaisesRegex(ValueError, 'Hole aliases'):
                feature_groups.read_positioned(second[:at]+new+second[at+len(old):])

    def test_cannot_reassign_or_duplicate_a_surviving_diameter_id(self):
        raw = compose(self.block, identity=self.uid.sketch, hole=self.hole, positioned=True, slot=2)
        own = integer(self.uid.line_id+172)
        for other, reason in ((112, 'Hole group identifiers'), (153, 'duplicate object identifier')):
            # Change both the driver's ID and its incoming references. The alias
            # and the group ID range must still agree after removing Hole 1.
            bad = raw.replace(own, integer(self.uid.line_id+other))
            with self.assertRaisesRegex(ValueError, reason):
                feature_groups.read_positioned(bad)

    def test_single_hole_refuses_a_spurious_roster_id(self):
        raw = compose(self.block, identity=self.uid.sketch, hole=self.hole, positioned=True, slot=2)
        row = spec_stream.parse(raw).rows[65]
        self.assertEqual(row.kind, 'Hole')
        first = raw.index(row.data, row.link, row.link_end)
        at = first+4  # _FtrList, count, 0, Solid 67, separator
        self.assertEqual(raw[at:at+1], compact(0))
        with self.assertRaisesRegex(ValueError, 'Hole private roster'):
            feature_groups.read_positioned(raw[:at]+compact(1)+raw[at+1:])

    def test_free_positions_cannot_be_read_as_driven(self):
        for cut in (None, self.cut):
            raw = compose(self.block, identity=self.uid.sketch, hole=self.hole, pocket=cut)
            with self.assertRaises(ValueError):
                feature_groups.read_positioned(raw)

    def test_mixed_positions_follow_the_slot_even_when_a_number_is_missing(self):
        groups = ((1, self.hole), (3, Through(55, 25, 10)))
        args = dict(identity=self.uid.sketch, groups=groups, positioned=True)
        for slots in ((1,), (3,)):
            raw = compose(self.block, **args, free_slots=slots)
            self.assertEqual(feature_groups._check_bindings(raw, positioned=True, free_slots=slots), (groups, None))
            with self.assertRaisesRegex(ValueError, 'unexpected free Hole'):
                feature_groups.read_groups(raw)
            with self.assertRaisesRegex(ValueError, 'unexpected free Hole'):
                feature_groups._check_bindings(raw, positioned=True, free_slots=(4-slots[0],))
        for bad in ((2,), (1, 1), (True,), (1.0,)):
            with self.assertRaisesRegex(ValueError, 'present Hole'):
                compose(self.block, **args, free_slots=bad)

    def test_equal_drivers_and_independent_sections(self):
        for bare, layout in (
                (False, ((93, 62, 82, 101, 106), (132, 93, 121, 140, 145))),
                (True, ((66, 25, 55, 74, 79), (105, 66, 94, 113, 118)))):
            with self.subTest(bare=bare):
                self.check_second_edit(self.repeated(bare=bare), self.repeated(14, bare=bare), layout)

    def check_second_edit(self, before, after, layout):
        first, second = spec_stream.parse(before), spec_stream.parse(after)
        self.assertEqual(feature_groups.read_holes(before), (self.hole, Through(43, 21, 10)))
        self.assertEqual(feature_groups.read_holes(after), (self.hole, Through(43, 21, 14)))
        self.assertEqual(before[first.last:], after[second.last:])
        changed = []
        for a, b in zip(first.rows, second.rows, strict=True):
            self.assertEqual(before[a.link:a.link_end], after[b.link:b.link_end])
            if before[a.offset:a.end] != after[b.offset:b.end]:
                changed.append((a.serial, a.role))
        for key, predecessor, sketch, driver, section in layout:
            fields = links(first.rows[key-1], first.words)
            self.assertEqual(fields['ResultIN'], (predecessor, 'ResultOUT'))
            self.assertEqual((fields['Sketch'], fields['Diameter'], fields['Profile']),
                             (sketch, driver, section))
        _, _, _, driver, section = layout[1]
        self.assertEqual(changed, [(driver, 'Diameter'), (section+6, 'Line'),
                                   (section+7, 'Point'), (section+8, 'Point')])

    def test_repeated_group_refuses_stale_or_shared_targets(self):
        payload = self.repeated()
        stream = spec_stream.parse(payload)
        rows = {r.serial:r for r in stream.rows}

        def uid(i):
            r = rows[i]
            return integer(decode(payload, r.offset, r.end, stream.words).ident)

        for entity, current, other, reason in (
                (132, 140, 101, 'Hole diameter driver'),
                (138, 94, 63, 'Hole limit predecessor'),
                (122, 159, 120, 'Hole solver constraints')):
            with self.subTest(entity=entity), self.assertRaisesRegex(ValueError, reason):
                row = rows[entity]
                offset = payload.index(uid(current), row.offset, row.end)
                feature_groups.read_holes(payload[:offset]+uid(other)+payload[offset+5:])

        # A coordinated replacement changes both member and link, and the
        # stored ID, to the other, equally sized diameter. Ownership still fails.
        op = rows[132]
        obj = payload[op.offset:op.end].replace(uid(140), uid(101))
        relation = payload[op.link:op.link_end].replace(compact(140), compact(101))
        changed = (payload[:op.offset]+obj+payload[op.end:op.link]+relation+payload[op.link_end:])
        with self.assertRaisesRegex(ValueError, 'parent'):
            feature_groups.read_holes(changed)

    def test_unsupported_bindings(self):
        for kw in (dict(positioned=True),
                   dict(hole=self.hole, slot=2),
                   dict(positioned=True, hole=self.hole, slot=True),
                   dict(positioned=True, hole=self.hole, slot=3),
                   dict(positioned=True, hole=self.hole, slot=2, second=Through(43, 21, 10)),
                   dict(pocket=replace(self.cut, x=1)),
                   dict(pocket=replace(self.cut, depth=None)),
                   dict(pocket=replace(self.cut, base=replace(self.block, height=28))),
                   dict(pocket=self.cut, hole=Through(20, 0, 10)),
                   dict(hole=Through(90, 0, 10)),
                   dict(second=self.hole),
                   dict(pocket=self.cut, hole=self.hole, second=Through(43, 21, 10)),
                   dict(pocket=self.cut, hole=self.hole, positioned=True, second=self.hole),
                   dict(pocket=self.cut, hole=self.hole, positioned=True, second=Through(12, 1, 10)),
                   dict(pocket=self.cut, hole=Through(55, 0, 10), positioned=True)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                compose(self.block, identity=self.uid.sketch, **kw)
