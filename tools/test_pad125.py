"""Public controls plus optional, local-only checks on two native families."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre.graph import word
from catre.spec_stream import ref
from catre.synchro import STALE, SYNCED, flag_at
from tools import audit103, identity117, k24, pad125, returned, state102

ROOT = Path(__file__).resolve().parents[1]
TWIN = os.environ.get('CATRE_TWIN125')
DEV = os.environ.get('CATRE_DEV48')
PAIR = audit103.UPDATED, audit103.STALE


def flip(data, offset, bit=1):
    return data[:offset]+bytes([data[offset] ^ bit])+data[offset+1:]


def omissions(plan, pending):
    """Use positions in the second file, which may have its own attribute order."""
    b = pad125.Snapshot(pending)
    for i, key in plan.markers:
        field, = [f for f in b.state.fields[i] if f.name == key]
        yield flip(pending, b.e.base+field.offset, SYNCED)
    for i in plan.flags:
        yield flip(pending, b.e.base+flag_at(b.e.rows[i]), STALE)
    yield flip(pending, b.regions[12].offset+b.product_offset, STALE)


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'examples/native/K5_11.CATPart').read_bytes()
        cls.plan = pad125.Forecast(cls.raw)
        cls.pending = k24.edit(cls.raw, 20, epoch=1900000000)[0]

    def test_existing_writer_control_is_a_different_body_layout(self):
        self.assertTrue(self.plan.compare(self.pending))
        self.assertEqual((len(self.plan.markers), len(self.plan.flags)), (9, 6))
        self.assertIn((3, 'ResultOUT'), self.plan.markers)
        with self.assertRaises(ValueError):
            self.plan.report()
        with self.assertRaises(ValueError):
            self.plan.compare(self.pending, 21)
        with self.assertRaises(ValueError):
            pad125.Forecast(self.pending)

    def test_omissions_and_extra_flag(self):
        trials = list(omissions(self.plan, self.pending))
        self.assertEqual(len(trials), 16)
        b = pad125.Snapshot(self.pending)
        trials.append(flip(self.pending, b.e.base+flag_at(b.e.rows[b.e.chain[0].sketch]), STALE))
        for trial in trials:
            with self.assertRaises(ValueError):
                self.plan.compare(trial)

    def test_conflicting_indexed_ids_and_mode_do_not_hide_behind_serials(self):
        for op in identity117.inspect(self.raw):
            for key in ('member', 'roster', 'mode'):
                with self.subTest(operation=op['kind'], key=key), self.assertRaises(ValueError):
                    self.plan.compare(flip(self.pending, op['spans'][key][0]+1))

    def test_solver_descriptor_and_radius_index(self):
        b = pad125.Snapshot(self.pending)
        e = b.e
        row, = [e.rows[i] for i in e.group('ConstraintDYS') if 'values' in b.state.links[i]]
        base = e.base+row.link_end-1-len(row.data)
        for key, delta in [('ftype', 30), ('values', 4)]:
            _, p = word(row.data, row.data.index(ref(e.w, key)), e.w)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'other link change'):
                self.plan.compare(flip(self.pending, base+p+delta))

    def test_other_solid_and_missing_display_reader(self):
        b = pad125.Snapshot(self.pending)
        with self.assertRaises(ValueError):
            self.plan.compare(flip(self.pending, b.regions[20].offset+10))
        with patch.dict('sys.modules', {'catpart.geometry.export': None}):
            self.assertIsNone(self.plan.compare(flip(self.pending, b.regions[36].offset+10)))

    def test_command_does_not_disclose_a_missing_path(self):
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(pad125.main(['PRIVATE-MISSING.CATPart']), 2)
        self.assertEqual(json.loads(output.getvalue()), dict(status='unsupported', pending_matches=None))


@skipUnless(TWIN, 'local R21 first return required')
class NativeTwin(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(TWIN)
        cls.raw = (cls.folder/'twin_first.CATPart').read_bytes()
        cls.resave = (cls.folder/'twin_resave.CATPart').read_bytes()
        cls.radius = (cls.folder/'twin_pending.CATPart').read_bytes()
        cls.plan = pad125.Forecast(cls.raw)

    def test_record_and_read_only_return_integration(self):
        with patch.object(k24, 'edit') as edit:
            forecast = self.plan.report()
            found = returned.saved(self.raw, (ROOT/'examples/native/K5_13.CATPart').read_bytes(), 'first', {})
            self.assertEqual(found['status'], 'unverified')
            self.assertEqual(found['k24'], 'unsupported')
            self.assertEqual(found['pad_prediction'], forecast)
            edit.assert_not_called()
        with self.assertRaises(ValueError):
            k24.Part(self.raw)
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(pad125.main([str(self.folder/'twin_first.CATPart')]), 0)
        record = json.loads((ROOT/'state/h125.json').read_text())
        self.assertEqual(record, json.loads(output.getvalue()))
        self.assertIsNone(record['pending_matches'])

    def test_spread_survives_reordering(self):
        a, b = self.plan, pad125.Forecast(self.resave)
        self.assertEqual((set(a.markers), a.flags), (set(b.markers), b.flags))
        self.assertEqual((len(a.markers), len(a.flags)), (8, 6))
        self.assertEqual(sum(f.offset != b.markers[k].offset for k, f in a.markers.items()), 1)
        self.assertEqual(sum(a.source.state.role(i) != 'none' for i in a.source.state.fields), 50)
        self.assertTrue({op.sketch for op in a.source.e.chain}.isdisjoint(a.flags))
        with self.assertRaises(ValueError):
            a.compare(self.resave)

    def test_radius_is_a_different_edit_and_a_counterexample_to_the_id_rule(self):
        a, b = self.plan.source, pad125.Snapshot(self.radius)
        m, f = state102.observed(a.state, b.state)
        self.assertEqual((len(m), len(f)), (13, 9))
        self.assertNotEqual(m, self.plan.markers.keys())
        self.assertNotEqual(f, self.plan.flags)
        changed, = [i for i in a.ids if a.ids[i] != b.ids[i]]
        self.assertEqual(a.e.rows[changed].role, 'Radius')
        self.assertNotEqual(k24.next_identifier(a.ids.values(), a.product_id), b.ids[changed])
        with self.assertRaises(ValueError):
            pad125.Forecast(self.radius)
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(pad125.main([str(self.folder/'twin_first.CATPart'), '--pending',
                                          str(self.folder/'twin_pending.CATPart')]), 1)
        self.assertFalse(json.loads(output.getvalue())['pending_matches'])

    def test_source_disagreements(self):
        a = self.plan.source
        e = a.e
        for (i, key), field in self.plan.markers.items():
            for at in (field.offset, field.offset-2):
                with self.subTest(serial=i, name=key, at=at), self.assertRaises(pad125.ERRORS):
                    pad125.Forecast(flip(self.raw, e.base+at))
        for i in self.plan.flags:
            with self.assertRaises(pad125.ERRORS):
                pad125.Forecast(flip(self.raw, e.base+flag_at(e.rows[i]), STALE))
        for i in e.group('HybridBody', 'Profile'):
            row = e.rows[i]
            name = 'ProfileList' if row.kind == 'Profile' else '_FtrList'
            for _, span in identity117._members(row, e.w, name, e.base).values():
                with self.assertRaises(pad125.ERRORS):
                    pad125.Forecast(flip(self.raw, span[1]-1))
        slots = identity117._modes(a.regions[30])[0]
        for op in e.chain:
            with self.assertRaises(pad125.ERRORS):
                pad125.Forecast(flip(self.raw, slots[op.sketch][0][2][0]))


@skipUnless(DEV and all((Path(DEV)/d).is_file() for d in PAIR), 'CAAclean Pad pair required')
class NativePlate(TestCase):
    def test_native_pending_save_and_all_omissions(self):
        before, pending = [(Path(DEV)/digest).read_bytes() for digest in PAIR]
        self.assertEqual(tuple(sha256(r).hexdigest() for r in (before, pending)), PAIR)
        plan = pad125.Forecast(before)
        self.assertEqual((len(plan.markers), len(plan.flags)), (29, 16))
        match = plan.compare(pending, 27)
        if match is None:
            self.skipTest('pinned display reader required')
        self.assertTrue(match)
        trials = list(omissions(plan, pending))
        self.assertEqual(len(trials), 46)
        for trial in trials:
            with self.assertRaises(ValueError):
                plan.compare(trial, 27)
