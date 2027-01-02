"""Transfer a physical Hole selection through the public STEP and edit commands."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import machining, rounded_part, step_frame, step_import
from catre.__main__ import main
from tools.test_section_solid181 import block
from tools.test_transfer215 import plate
from tools.transfer175 import write_step


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'needs Open CASCADE and SciPy')
class Placement(TestCase):
    def cli(self, *args, error=None):
        out, err = StringIO(), StringIO()
        with patch('sys.argv', ['catre', *map(str, args)]), redirect_stdout(out), redirect_stderr(err):
            if error is None:
                main()
                return json.loads(out.getvalue())
            with self.assertRaises(SystemExit) as failure:
                main()
            self.assertEqual(failure.exception.code, 2)
            self.assertRegex(err.getvalue(), error)

    def test_equal_bores_exchange_ordinals_on_a_tilted_plate(self):
        from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

        move = gp_Trsf()
        move.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(1, 2, 5)), 2.95)
        move.SetTranslationPart(gp_Vec(23, 12, 44))
        with TemporaryDirectory() as folder:
            src, dst, changed = (Path(folder, name+'.CATPart') for name in ('base', 'moved', 'edit'))
            for path, solid in ((src, plate(diameter=6.)), (dst, step_frame.transform(plate(diameter=6.), move))):
                step = path.with_suffix('.step')
                write_step(solid, step)
                self.cli('import-step', step, path, '--rounded', '--constrain-outline')

            args = ('edit', dst, 'bore1.diameter', 5., changed, '--pick-from', src)
            self.cli(*args, '--expect-sha256', '0'*64, error='revision')
            self.cli(*args, '--expect-reference-sha256', '0'*64, error='reference revision')
            self.cli(*args, '--face', 'opposite', error='no complete registration')
            self.assertFalse(changed.exists())
            digest = sha256(dst.read_bytes()).hexdigest()
            report = self.cli(*args, '--expect-sha256', digest, '--face', 'same',
                              '--expect-reference-sha256', sha256(src.read_bytes()).hexdigest())
            self.assertEqual(report['pick']['source'], 'bore1.diameter')
            self.assertEqual(report['pick']['target'], 'bore2.diameter')
            self.assertEqual(report['pick']['target_sha256'], digest)
            self.assertEqual(report['pick']['reference_sha256'], sha256(src.read_bytes()).hexdigest())
            self.assertFalse(report['native_edit_verified'])
            self.assertEqual([b.diameter for b in rounded_part.inspect(changed.read_bytes())[0].bores], [6., 5.])
            exported = changed.with_suffix('.step')
            self.cli('export-step', changed, exported, '--place-like', dst.with_suffix('.step'))
            expected = step_frame.transform(plate(diameter=5.), move)
            check = machining.compare(expected, step_import.read_solid(exported))
            self.assertEqual(check['symmetric_difference_mm3'], 0.)

    def test_ambiguous_pick_never_falls_back_to_the_local_ordinal(self):
        with TemporaryDirectory() as folder:
            src, dst, out = (Path(folder, name+'.CATPart') for name in ('base', 'copy', 'edit'))
            src.write_bytes(rounded_part.build(block(radius=2.))[0])
            dst.write_bytes(src.read_bytes())
            edit = ('edit', dst, 'bore1.diameter', 3., out)
            self.cli(*edit, '--pick-from', src, error='ambiguous')
            self.cli(*edit, '--face', 'same', error='--pick-from')
            self.cli(*edit, '--expect-reference-sha256', '0'*64, error='--pick-from')
            self.cli(*edit, '--pick-from', src, '--also', 'bore2.diameter', 3., error='single diameter')
            self.assertFalse(out.exists())
            local = self.cli(*edit)
            self.assertNotIn('pick', local)
            self.assertEqual(local['editable_mm']['bore1.diameter'], 3.)
            self.assertEqual(local['editable_mm']['bore2.diameter'], 3.2)
