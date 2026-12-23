"""Known differences of the generated circle examples. A fix must change this test."""
import json
import os
from pathlib import Path
from unittest import TestCase, main, skipUnless

from catre.check_document import read_regions
from tools.gaps104 import audit, containers, face_lists, tag_order

ROOT = Path(__file__).resolve().parents[1]
COHORT = os.environ.get('CATRE_DEV83')


class GapTests(TestCase):
    def test_generated_example(self):
        regions = read_regions((ROOT/'examples/native/K5_11.CATPart').read_bytes())
        self.assertEqual(tag_order(regions), [('first', 'Pad', True), ('later', 'Pocket', True)])
        self.assertEqual(face_lists(regions), [(25, True), (26, True), (60, False), (61, False)])
        self.assertEqual(containers(regions), dict(link_status=False, camera=False, preview=False))

    @skipUnless(COHORT, 'local R21 development inputs required')
    def test_snapshot(self):
        self.assertEqual(audit(Path(COHORT)), json.loads((ROOT/'state/h104.json').read_text()))


if __name__=='__main__':
    main()
