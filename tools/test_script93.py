"""Static producer controls. The snippets below are parsed as bytes only."""
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from tools import script93

ROOT = Path(__file__).resolve().parents[1]
SOURCES = os.environ.get('CATRE_CAA_SOURCES')

POINT = b'''Sub CreatePointSketch(body, plane, title, ByVal x, ByVal y)
  ' factory.CreatePoint(100, 200)
  factory.CreatePoint(x+2, y-1)
End Sub
'''


class LiteralTests(TestCase):
    def test_literal_and_bound_offsets(self):
        env = {'cx': 7, 'delta': 2.5}
        self.assertEqual(script93.number(' -3.25 ', env), -3.25)
        self.assertEqual(script93.number('cx-delta', env), 4.5)
        self.assertEqual(script93.number('-8+delta', env), -5.5)
        calls = ('g.CreateLine(-2,1,cx+3,4): g.CreateClosedCircle(0,-1,delta): '
                 'g.CreateCircle(0,0,2,1,3): g.CreatePoint 5,6')
        self.assertEqual(script93.primitives(calls, env), [
            ['Line', -2, 1, 10, 4], ['ClosedCircle', 0, -1, 2.5],
            ['Circle', 0, 0, 2, 1, 3], ['Point', 5, 6]])

    def test_reject_expressions_and_wrong_arity(self):
        for value in ('missing', 'x*2', '1+2+3', 'cos(x)', 'x.value', '2 & 3', ''):
            with self.subTest(value=value), self.assertRaises(ValueError):
                script93.number(value, {'x': 4})
        for call in ('g.CreatePoint(1)', 'g.CreateLine(1,2,3,4,5)',
                     'g.CreateClosedCircle(1,,4)', 'g.CreateCircle(0,0,1)'):
            with self.subTest(call=call), self.assertRaises(ValueError):
                script93.primitives(call, {})

    def test_wrong_digest_precedes_parsing(self):
        with patch.object(Path, 'read_bytes', return_value=b'unverified input'):
            for key in script93.SOURCES:
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'wrong source digest'):
                    script93.read(ROOT, key)


class ProducerTests(TestCase):
    def test_nested_order_and_comments(self):
        data = b'''Sub BuildMain(doc)
  BuildChild doc
  ' Sketch.Name = "Sketch_Ignored"
  CreatePointSketch body, plane, "Position_Target", -3, 5
End Sub
Sub BuildChild(doc)
  Sketch.Name = "Sketch_Outline"
  g.CreateLine(0, 0, 2, 0)
  g.CreateLine(2, 0, 2, 5)
End Sub
''' + POINT
        self.assertEqual(script93.Producer(data).plan('BuildMain'), [
            dict(alias='Sketch_Outline', line=7, geometry=[['Line', 0, 0, 2, 0],
                                                          ['Line', 2, 0, 2, 5]]),
            dict(alias='Position_Target', line=4, geometry=[['Point', -1, 4]])])

    def test_helper_argument_count(self):
        producer = script93.Producer(POINT)
        for args in (', 4', ', 4, 5, 6', ',4,,5', ',4,5,'):
            with self.subTest(args=args), self.assertRaises(ValueError):
                producer.invoke('CreatePointSketch', args)

    def test_wrapper_arguments_are_distinct_from_coordinates(self):
        plan = script93.Producer(b'Sub MakeCircleSketch(body, plane, title, x, y, r, outSketch)\n'
                                 b'  g.CreateClosedCircle(x,y,r)\nEnd Sub\n')
        expected = [['ClosedCircle', -4, 3, 10]]
        self.assertEqual(plan.invoke('MakeCircleSketch', ', -4, 3, 10, result'), expected)
        self.assertEqual(plan.invoke('CircleSketch', ', -4, 3, 10'), expected)
        with self.assertRaises(ValueError):
            plan.invoke('MakeCircleSketch', ', -4, 3, 10')
        with self.assertRaises(ValueError):
            plan.invoke('CircleSketch', ', -4, 3, 10, result')

    def test_duplicate_routine_is_ambiguous(self):
        for name in (b'CreatePointSketch', b'createpointsketch'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                script93.Producer(POINT + b'Function '+name+b'(q)\n  q = 3\nEnd Function\n')

    def test_duplicate_and_incomplete_sketch(self):
        one = b's.Name = "Sketch_One"\ng.CreatePoint(0,0)\n'
        for body in (one+one, b's.Name = "Sketch_Only"\n', b'g.CreatePoint(1,2)\n'):
            model = script93.Producer(b'Sub BuildA(doc)\n'+body+b'End Sub\n')
            with self.subTest(body=body), self.assertRaises(ValueError):
                model.plan('BuildA')

    def test_recursive_call(self):
        model = script93.Producer(b'Sub BuildA(doc)\nBuildB doc\nEnd Sub\n'
                                  b'Sub BuildB(doc)\nBuildA doc\nEnd Sub\n')
        with self.assertRaisesRegex(ValueError, 'cycle'):
            model.plan('BuildA')

    def test_explicit_bindings_excluded(self):
        for text in (b'g.AddMonoEltCst', b'g.AddBiEltCst', b'g.AddTriEltCst',
                     b's.constraints', b'g.Center = p', b'g.StartPoint=p', b'g.EndPoint = p'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'explicit'):
                script93.Producer(text)

    def test_audit_keeps_failed_attempts_and_reopen_separate(self):
        sources = dict.fromkeys(script93.SOURCES, b'')
        sources['probe'] = b'''RunProbe "example.CATPart", "trial"
Case "trial": BuildTrial doc
Sub BuildTrial(doc)
  sk.Name = "Sketch_One"
  factory.CreateClosedCircle(3, 5, 1)
End Sub
'''
        sources['core'] = (b'Sub GenerateVersionParts()\nEnd Sub\n'
                           b'Sub GenerateBusinessVersionPair()\nEnd Sub\n')
        sources['ledger'] = (b'file\tstatus\nexample.CATPart|sibling.CATPart\tfailed\n'
                             b'example.CATPart\tgenerated\nexample.CATPart\tfailed\n')
        sources['reopen'] = json.dumps(dict(file='folder/example.CATPart',
                                            status='verified')).encode('utf-8-sig')
        with patch.object(script93, 'read', side_effect=lambda _, key: sources[key]):
            plans = script93.audit(ROOT)['plans']
        self.assertEqual(set(plans), {'example.CATPart'})
        record = plans['example.CATPart']
        self.assertEqual(record['ledger'], {'failed': 2, 'generated': 1})
        self.assertEqual(record['reopen'], 'verified')
        self.assertEqual(record['recipes']['probe'][0]['geometry'], [['ClosedCircle', 3, 5, 1]])


@skipUnless(SOURCES and all((Path(SOURCES)/Path(k).name).is_file() for k,_ in script93.SOURCES.values()),
            'set CATRE_CAA_SOURCES to the seven pinned local inputs')
class SourceTests(TestCase):
    def test_snapshot(self):
        expected = json.loads((ROOT/'state/h093.json').read_text(encoding='utf-8'))
        self.assertEqual(script93.audit(Path(SOURCES)), expected)
