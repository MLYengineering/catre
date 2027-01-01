"""The page for the CAD program and its record say the same, and every rule leads somewhere."""
from pathlib import Path
import re
from unittest import TestCase, main

from tools import cad_rules as R


class Rules(TestCase):
    def test_the_page_is_made_from_the_record(self):
        text = R.PAGE.read_text(encoding='utf8')
        self.assertEqual(R.page(text), text, 'run python3 -m tools.cad_rules page --write')

    def test_each_rule_is_complete(self):
        found = R.rules()
        self.assertEqual(len({r['id'] for r in found}), len(found))
        for r in found:
            with self.subTest(r['id']):
                self.assertIn(r['level'], R.LEVELS)
                self.assertTrue(r['field'] and r['writes'])
                if r['source'].startswith('h'):
                    self.assertTrue((R.ROOT/f'formats/{r["source"]}.md').exists())
                n = r['designs']
                if r['level'] == 'lead' and n is not None:          # few designs are never more than a lead
                    self.assertLess(sum(n) if isinstance(n, list) else n, 10)
                if r['level'] == 'counted' and n is not None:
                    self.assertGreaterEqual(sum(n) if isinstance(n, list) else n, 5)
                if r['level'] == 'open':
                    self.assertIn('do not write', r['writes'])
        for x in R.record()['lift']:
            self.assertIn(x['rule'], {r['id'] for r in found})

    def test_an_operation_gets_its_own_rules_and_the_general_ones(self):
        ids = {r['id'] for r in R.rules('chamfer')}
        self.assertTrue({'chamfer-side', 'body-chain', 'off'} <= ids)
        self.assertFalse({'pad-rev', 'hole-rev'} & ids)

    def test_links_of_the_page_lead_to_files(self):
        for to in re.findall(r'\]\((?!http)([^)#]+)', R.PAGE.read_text(encoding='utf8')):
            self.assertTrue((R.PAGE.parent/to).exists(), to)


if __name__ == '__main__':
    main()
