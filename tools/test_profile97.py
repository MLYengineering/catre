"""H-097 rule profile. Runs without the corpus. CATRE_PUBLIC97 enables the re-mining test."""
from contextlib import redirect_stdout
import copy
from io import StringIO
import json
import os
from pathlib import Path
from unittest import SkipTest, TestCase, main

from catre.check_document import read_regions
from tools import profile97
from tools.profile97 import Unreadable, checked, entries, mine, novel, signature, tokens, violations

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
MANIFEST = '''sha256,kind,size_bytes,split,reported_version,detected_version,repo,path,local_path,source_url,copies,magic_ok
aa,part,10,dev,,V5R21SP0HF0,o/one,a.CATPart,x,https://example.invalid/a,1,yes
bb,part,20,held-out,,V5R21SP0HF0,o/one,b.CATPart,x,https://example.invalid/b,1,yes
cc,product,30,dev,,V5R21SP0HF0,o/one,c.CATProduct,x,https://example.invalid/c,1,yes
dd,part,40,dev,,V5R19SP2HF0,o/two,d.CATPart,x,https://example.invalid/d,1,yes
ee,part,50,dev,,,o/two,e.CATPart,x,https://example.invalid/e,1,yes
ff,part,60,dev,,V5R21SP0HF0,o/two,f.CATPart,x,https://example.invalid/f,1,no
'''


def base():
    return signature((NATIVE/'K5_11.CATPart').read_bytes())


def population(count=36, change=None):
    """Copies of the K5.11 signature in three groups. `change(i, sig)` varies member i."""
    out = []
    for i in range(count):
        sig = copy.deepcopy(base())
        if change:
            change(i, sig)
        out.append((f'group_{i % 3}', sig))
    return out


def texts(found, family):
    return [v[1] for v in found if v[0] == family]


class CatalogTests(TestCase):
    def test_walker_agrees_with_the_strict_reader(self):
        for name in profile97.EXAMPLES:
            raw = (NATIVE/name).read_bytes()
            strict = read_regions(raw)
            walked = entries(raw)
            self.assertEqual([(e[3], e[0], e[1], e[4]) for e in walked],
                             [(seq, r.name, r.kind, r.parent) for seq, r in sorted(strict.items())])
            self.assertEqual([e[2] for e in walked], [r.payload for _, r in sorted(strict.items())])

    def test_padding_is_accepted_and_damage_is_refused(self):
        raw = (NATIVE/'K5_11.CATPart').read_bytes()
        self.assertEqual(entries(raw+bytes(512)), entries(raw))
        for bad, reason in ((raw+b'x', 'trailer'), (raw[:-9], 'trailer'), (b'X'+raw[1:], 'signature'),
                            (raw[:8]+bytes(4)+raw[12:], 'tail'), (raw[:len(raw)//2], 'trailer')):
            with self.assertRaises(Unreadable) as caught:
                entries(bad)
            self.assertEqual(str(caught.exception), reason)
        cut = int.from_bytes(raw[8:12], 'big')+300
        with self.assertRaises(Unreadable):
            entries(raw[:cut]+bytes(len(raw)-cut-8)+b'CB__END\0')

    def test_signature_of_k511(self):
        sig = base()
        self.assertEqual(sig['containers'], ['CATProdCont', 'CATPrtCont', 'CGMGeom', 'CATMFBRP', 'CATSeeBodyCont',
                                             'CATBRepModeContainer', 'CATStdCont', 'CATCGRCont'])
        self.assertEqual(len(sig['streams']), 11)
        self.assertNotIn('CATIA1/CATPreview', sig['streams'])
        self.assertEqual(sig['companions']['CGMGeom'], ['CATStorageProperty'])
        self.assertEqual(sig['companions']['CATPrtCont'], ['CATPropertySets', 'CATStorageProperty'])
        self.assertEqual(sig['heads']['CATIA1/TimeStamp'], [7, 'cd020204040301'])
        self.assertEqual((sig['part']['rows'], len(sig['part']['kinds']), sig['product']['rows']), (79, 33, 4))
        self.assertEqual(sig['part']['kinds']['2DLine'], 4)
        self.assertIn('LENGTH.Radius', sig['part']['roles'])
        self.assertIn('NewLength', sig['part']['words'])
        self.assertNotIn('Radius', sig['part']['words'])
        self.assertIn('Profile', sig['part']['fields']['Pocket']['has'])

    def test_only_development_parts_are_selected(self):
        rows = profile97.manifest_rows(MANIFEST)
        self.assertEqual([(r['sha256'], r['release']) for r in rows], [('aa', 'R21'), ('dd', 'R19'), ('ee', 'unknown')])
        self.assertEqual(profile97.release_of('V5R21SP0HF0'), 'R21')
        self.assertEqual(profile97.release_of('CATIA V6'), 'unknown')


class MiningTests(TestCase):
    def test_a_member_of_the_population_passes(self):
        rules = mine(population())
        self.assertEqual(violations(rules, base()), [])
        self.assertEqual(novel(rules, base()), [])
        self.assertGreater(checked(rules, base())['universal'], 100)

    def test_universal_rule_and_its_counterexample(self):
        rules = mine(population())
        self.assertIn('stream:CATIA1/Format', rules['universal'])
        sig = base()
        sig['streams'].remove('CATIA1/Format')
        self.assertEqual(texts(violations(rules, sig), 'universal'), ['lacks stream:CATIA1/Format'])
        # One native without the stream and it is no rule any more.
        rules = mine(population(change=lambda i, s: s['streams'].remove('CATIA1/Format') if i == 7 else None))
        self.assertNotIn('stream:CATIA1/Format', rules['universal'])
        self.assertEqual(violations(rules, sig), [])

    def test_conditional_rule_needs_support_width_and_no_exception(self):
        def holes(members, bare=()):
            def change(i, sig):
                if i in members:
                    sig['part']['kinds']['Hole'] = 1
                    if i not in bare:
                        sig['part']['words'].append('ThreadTable')
            return change
        sig = base()
        sig['part']['kinds']['Hole'] = 2
        rules = mine(population(change=holes(range(24))))
        self.assertEqual(rules['conditional']['part.kind:Hole'], dict(files=24, groups=3, then=['part.word:ThreadTable']))
        self.assertEqual(violations(rules, sig), [['conditional', 'lacks part.word:ThreadTable, present in every '
                                                   'native with part.kind:Hole', 24]])
        self.assertEqual(violations(rules, base()), [])
        self.assertEqual(checked(rules, sig)['conditional'], 1)
        for weak in (holes(range(24), bare={5}), holes(range(12)), holes([i for i in range(36) if i % 3 != 2])):
            other = mine(population(change=weak))
            self.assertNotIn('part.word:ThreadTable', other['conditional'].get('part.kind:Hole', {}).get('then', ()))

    def test_field_rules(self):
        rules = mine(population())
        self.assertIn('Profile', rules['fields']['part.Pad']['required'])
        self.assertEqual(rules['fields']['part.Pad']['rows'], 36)
        sig = base()
        del sig['part']['fields']['Pad']['has']['Profile']
        sig['part']['fields']['Pad']['has']['Bogus'] = 1
        self.assertEqual(texts(violations(rules, sig), 'field'),
                         ['part.Pad row without Profile', 'part.Pad row with unseen Bogus'])
        # Too few native rows give no rule.
        self.assertNotIn('part.Pad', mine(population(count=24))['fields'])

    def test_order_rules(self):
        rules = mine(population())
        self.assertIn(['CATPrtCont', 'CGMGeom'], rules['order'])
        sig = base()
        sig['containers'][1], sig['containers'][2] = sig['containers'][2], sig['containers'][1]
        self.assertEqual(texts(violations(rules, sig), 'order'), ['CGMGeom precedes CATPrtCont'])

        def swap(i, s):
            if i == 4:
                s['containers'][1], s['containers'][2] = s['containers'][2], s['containers'][1]
        self.assertNotIn(['CATPrtCont', 'CGMGeom'], mine(population(change=swap))['order'])

    def test_head_rules(self):
        rules = mine(population())
        self.assertEqual(rules['heads']['CATIA1/TimeStamp']['length'], 7)
        sig = base()
        sig['heads']['CATIA1/TimeStamp'] = [8, 'ce020204040301ff']
        self.assertEqual(texts(violations(rules, sig), 'head'),
                         ['CATIA1/TimeStamp has 8 bytes, natives 7', 'CATIA1/TimeStamp byte 0 is ce, natives cd'])

        def vary(i, s):
            if i == 9:
                s['heads']['CATIA1/TimeStamp'] = [9, 'aa'+s['heads']['CATIA1/TimeStamp'][1][2:]]
        loose = mine(population(change=vary))['heads']['CATIA1/TimeStamp']
        self.assertEqual((loose['length'], '0' in loose['bytes'], loose['bytes']['1']), (None, False, '02'))

    def test_count_relations(self):
        def sketches(i, s):
            s['part']['kinds']['PRTSketch'] = s['part']['kinds']['SketchSupport'] = 1+i % 4
        rules = mine(population(change=sketches))
        relation = dict(a='PRTSketch', b='SketchSupport', a_times=1, b_times=1, files=36)
        self.assertIn(relation, rules['relations'])
        sig = base()
        sig['part']['kinds']['SketchSupport'] = 3
        self.assertEqual(texts(violations(rules, sig), 'relation'),
                         ['1 x PRTSketch = 1 x SketchSupport in natives, here 2 and 3'])

        def broken(i, s):
            sketches(i, s)
            if i == 11:
                s['part']['kinds']['SketchSupport'] += 1
        self.assertNotIn(relation, mine(population(change=broken))['relations'])
        # Without variation an equal count is no evidence.
        self.assertNotIn(relation, mine(population())['relations'])


class RecordedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((ROOT/'state/h097.json').read_text(encoding='utf8'))
        cls.rules = json.loads((ROOT/'state/h097_rules.json').read_text(encoding='utf8'))

    def test_recorded_results_reproduce_without_the_corpus(self):
        self.assertEqual((self.report['hypothesis'], self.report['catia_tested'], self.report['release']),
                         ('H-097', False, 'R21'))
        self.assertEqual((self.report['cohort']['files'], self.rules['files']), (196, 196))
        self.assertEqual(sorted(self.report['cohort']['repositories']), [f'producer_{i}' for i in range(1, 5)])
        for name in profile97.EXAMPLES:
            sig = signature((NATIVE/name).read_bytes())
            recorded = self.report['examples'][name]
            found = violations(self.rules, sig)
            self.assertEqual(json.loads(json.dumps(found)), recorded['list'])
            self.assertEqual((len(found), checked(self.rules, sig)), (recorded['violations'], recorded['checked']))
            self.assertEqual(novel(self.rules, sig), recorded['not_seen_in_two_producers'])

    def test_what_the_population_says_about_k511(self):
        k511 = self.report['examples']['K5_11.CATPart']
        self.assertEqual(texts(k511['list'], 'universal'), ['lacks stream:CATIA1/CATPreview'])
        self.assertEqual(k511['by_family'], dict(universal=1, conditional=21))
        self.assertEqual(sum(k511['checked'].values()), 620)
        self.assertEqual({f: n for f, n in k511['checked'].items() if f not in k511['by_family']},
                         dict(field=81, order=26, head=260, relation=17))
        missing = {v[1].split(',')[0][6:] for v in k511['list']}
        self.assertLessEqual({'part.word:Prism_EndLimit_Length', 'part.word:center_offset', 'part.kind:BrpRsur'}, missing)
        self.assertNotIn('container:CameraStartupContainer', missing)
        self.assertIn('container:CameraStartupContainer', k511['nearest']['all_have'])
        self.assertEqual((k511['nearest']['files'], k511['nearest']['groups']), (10, 4))

    def test_rules_carry_names_of_the_format_only(self):
        text = (ROOT/'state/h097.json').read_text(encoding='utf8')+(ROOT/'state/h097_rules.json').read_text(encoding='utf8')
        self.assertNotRegex(text, r'github|https?:|[A-Za-z]:\\\\|/home/|\.CATPart"(?!: \{)')
        for token in self.rules['vocabulary']:
            self.assertTrue(token.startswith(profile97.STRUCTURAL), token)

    def test_check_command_and_a_damaged_signature(self):
        said = StringIO()
        with redirect_stdout(said):
            self.assertEqual(profile97.main(['check', str(NATIVE/'K5_11.CATPart')]), 0)
        printed = json.loads(said.getvalue())
        self.assertEqual((printed['violations'], printed['native_files'], printed['catia_tested']), (22, 196, False))
        sig = base()
        sig['containers'].remove('CGMGeom')
        sig['heads']['CATIA1/Format'][1] = 'ff'+sig['heads']['CATIA1/Format'][1][2:]
        found = violations(self.rules, sig)
        self.assertIn('lacks container:CGMGeom', texts(found, 'universal'))
        self.assertIn('CATIA1/Format byte 0 is ff, natives 5e', texts(found, 'head'))


class CorpusTests(TestCase):
    def test_mining_reproduces_the_recorded_report(self):
        folder = os.environ.get('CATRE_PUBLIC97')
        if not folder or not (Path(folder)/'signatures.json').is_file():
            raise SkipTest('CATRE_PUBLIC97 does not name a fetched and extracted folder')
        report, rules = profile97.profile(Path(folder))
        rules['release'] = 'R21'
        self.assertEqual(json.loads(json.dumps(report)), json.loads((ROOT/'state/h097.json').read_text(encoding='utf8')))
        self.assertEqual(json.loads(json.dumps(rules)),
                         json.loads((ROOT/'state/h097_rules.json').read_text(encoding='utf8')))


if __name__ == '__main__':
    main()
