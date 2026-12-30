"""H-157 · R21 feature groups, checked independently of the CGM backend."""
from dataclasses import replace
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from catre import feature_groups, hole_spec, pocket, spec_stream
from catre.check_document import read_regions
from catre.construct import Block, integer
from catre.feature_groups import compose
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

    def test_unsupported_bindings(self):
        for kw in (dict(positioned=True, hole=self.hole),
                   dict(pocket=replace(self.cut, x=1)),
                   dict(pocket=replace(self.cut, depth=None)),
                   dict(pocket=replace(self.cut, base=replace(self.block, height=28))),
                   dict(pocket=self.cut, hole=Through(20, 0, 10)),
                   dict(hole=Through(90, 0, 10)),
                   dict(pocket=self.cut, hole=Through(55, 0, 10), positioned=True)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                compose(self.block, identity=self.uid.sketch, **kw)
