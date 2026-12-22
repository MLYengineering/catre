"""Static extraction of local sketch primitives from pinned CAAclean producers.

No script, expression evaluator, CAD application or network access is used.
The grammar is deliberately restricted to the literal calls in these sources.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from catre.scope import need

PIN = '1df402e3dcf057fb11d3d3be1602a12e19f9b88b'
ROOT = '3DjiexiCAA/tests/caa_completion/'
SOURCES = {
    'core': (ROOT+'generators/generate_core_fixtures.vbs',
             '7606777a501b2725378826371af4e7d80a1419202957a8bc22a539bb1d5d8386'),
    'probe': (ROOT+'generators/generate_advanced_fixtures.vbs',
              '5399a10f79c3ae3d0cdf65c431bbe84f8ad26195cf76c86f8cb49768ac1c8c02'),
    'repair': (ROOT+'CAA_R21_Standalone_Advanced_Repair/generate_one_advanced_fixture.vbs',
               '11e89b440b9954acdac1fe907cb1babb1501900aba707604c6363d383386ca17'),
    'fta': (ROOT+'generators/prepare_fta_scaffolds.vbs',
            'f07240357ffcab184bd60b599f10702b4f1d4dec22f80bb25838334e731ce189'),
    'hole': ('3DjiexiCAA/tools/generate_partdesign_hole_fixtures.vbs',
             'e82250c9cbb01fba53612f5af9ed33b97c4f8a1813a5c8e5aa1e5c7ba62031e7'),
    'ledger': (ROOT+'fixtures_manual/generation_ledger.tsv',
               'c46dc6d89c14df6cd4c90129ff1e51e551795427753a8fe637226b7065b4f1eb'),
    'reopen': (ROOT+'fixtures_manual/fixture_reopen_evidence.jsonl',
               '7b79d9aba6b3561267eeb6cc287d2f72a86aea6d0bd1facf872bf4ef90bfb298'),
}
WIDTH = {'Line':4,'ClosedCircle':3,'Circle':5,'Point':2}
DRAW = re.compile(r'\.Create(ClosedCircle|Circle|Point|Line)\b[ (]+([^:)]+)')
CALL = re.compile(r'\b(Add\w+Sketch|CreatePointSketch|(?:Make)?(?:Rect|Circle)Sketch|'
                  r'AddBlockToBody|AddToolBody)\b[ (]+[^:]*?"((?:Sketch_|Position_)\w+)"([^:)]*)')


def read(folder, key):
    path,digest = SOURCES[key]
    raw = (folder/Path(path).name).read_bytes()
    need(sha256(raw).hexdigest()==digest,'wrong source digest for '+key)
    return raw


def number(token, env):
    """Signed literal or parameter, optionally plus/minus one parameter or literal."""
    parts = re.fullmatch(r'(-?\d+(?:\.\d+)?|[A-Za-z]\w*)(?:([+-])(\d+|[A-Za-z]\w*))?',token.strip())
    need(parts,'unsupported coordinate expression')
    a,op,b = parts.groups()
    def value(s):
        if s[0].isalpha():
            need(s in env,'unbound operand')
            return env[s]
        return float(s)
    return value(a) if op is None else value(a)+(1 if op=='+' else -1)*value(b)


def primitives(text, env):
    out = []
    for kind,body in DRAW.findall(text):
        values = [number(t,env) for t in body.split(',')]
        need(len(values)==WIDTH[kind],'wrong primitive arity')
        out.append([kind,*values])
    return out


class Producer:
    def __init__(self, data):
        self.text = data.decode('ascii')
        need(not re.search(r'Add(?:Mono|Bi|Tri)EltCst|\.Constraints\b|\.(?:Center|StartPoint|EndPoint)\s*=',
                           self.text,re.I),'explicit constraints or links require a new model')
        self.blocks = {}
        for match in re.finditer(r'^(Sub|Function) (\w+)\(([^)]*)\)\s*?\n(.*?)^End \1\b',
                                 self.text,re.M|re.S):
            _,name,args,body = match.groups()
            params = [x.strip().split()[-1] for x in args.split(',') if x.strip()]
            need(name.lower() not in {k.lower() for k in self.blocks},'duplicate routine')
            start = self.text.count('\n',0,match.start(4))+1
            self.blocks[name] = params,[(i,line) for i,line in enumerate(body.splitlines(),start)
                                        if not line.lstrip().startswith("'")]

    def invoke(self, name, args):
        extra = {'MakeRectSketch':1,'MakeCircleSketch':1,'AddBlockToBody':2,'AddToolBody':1}.get(name,0)
        if name in ('RectSketch','AddBlockToBody'):
            name = 'MakeRectSketch' if 'MakeRectSketch' in self.blocks else 'RectSketch'
        if name in ('CircleSketch','AddToolBody'):
            name = 'MakeCircleSketch' if 'MakeCircleSketch' in self.blocks else 'CircleSketch'
        params,lines = self.blocks[name]
        # The first three arguments identify the body, plane and sketch name.
        keys = params[3:]
        if name.startswith('Make'):
            need(keys[-1]=='outSketch','output argument')
            keys = keys[:-1]
        args = args.strip()
        tokens = [s.strip() for s in args.removeprefix(',').split(',')] if args else []
        need(all(tokens),'missing call argument')
        need(len(tokens)==len(keys)+extra,'wrong call arity')
        env = {k:number(t,{}) for k,t in zip(keys,tokens)}
        out = [p for _,text in lines for p in primitives(text,env)]
        need(out,'no geometry in '+name)
        return out

    def plan(self, sub, stack=()):
        need(sub not in stack,'nested generator cycle')
        _,lines = self.blocks[sub]
        rows = []
        active = None
        for line,text in lines:
            nested = re.match(r'\s*(Build\w+) doc\b',text)
            if nested:
                rows.extend(self.plan(nested[1],stack+(sub,)))
            call = CALL.search(text)
            if call:
                name,alias,args = call.groups()
                rows.append(dict(alias=alias,line=line,geometry=self.invoke(name,args)))
                active = None
                continue
            label = re.search(r'\.Name = "(Sketch_\w+)"',text)
            if label:
                active = dict(alias=label[1],line=line,geometry=[])
                rows.append(active)
            if DRAW.search(text):
                need(active is not None,'unscoped geometry')
                active['geometry'].extend(primitives(text,{}))
        need(len({s['alias'] for s in rows})==len(rows) and all(s['geometry'] for s in rows),
             'incomplete named sketch')
        return rows

    def outputs(self, key):
        if key=='hole':
            for name in re.findall(r'BuildPath\(outputDir, "(partdesign_holes_\w+.CATPart)"',self.text):
                yield name,'BuildUpdatedPart'
            return
        if key=='fta':
            for name in re.findall(r'^BuildFtaCarrier "(\w+)"',self.text,re.M):
                yield name+'_scaffold.CATPart','BuildFtaCarrier'
            return
        cases = dict(re.findall(r'Case "(\w+)": (Build\w+) doc',self.text))
        if key=='repair':
            for case,name in re.findall(r'Case "(\w+)"\s+resolvedFile = "(\w+.CATPart)"',self.text):
                yield name,cases[case]
        else:
            for name,case in re.findall(r'^(?:GeneratePart|RunProbe) "(\w+.CATPart)", "(\w+)"',
                                        self.text,re.M):
                yield name,cases[case]
        if key=='core':
            for sub in ('GenerateVersionParts','GenerateBusinessVersionPair'):
                for _,line in self.blocks[sub][1]:
                    match = re.search(r'BuildPath\(outputDir, "(\w+.CATPart)"',line)
                    if match:
                        yield match[1],sub


def audit(folder):
    counts = defaultdict(Counter)
    for entry in read(folder,'ledger').splitlines()[1:]:
        # Only the first two ASCII columns are needed. Retain every outcome.
        keys,status = entry.split(b'\t')[:2]
        for name in keys.split(b'|'):
            if name.endswith(b'.CATPart'):
                counts[name.decode('ascii')][status.decode('ascii')] += 1
    evidence = {}
    for entry in read(folder,'reopen').decode('utf-8-sig').splitlines():
        if entry.strip():
            item = json.loads(entry)
            evidence[re.split(r'[/\\]',item['file'])[-1]] = item['status']
    plans = {}
    for key in ('core','probe','repair','hole','fta'):
        generator = Producer(read(folder,key))
        for name,sub in generator.outputs(key):
            rows = generator.plan(sub)
            if not rows:
                continue
            record = plans.setdefault(name,dict(ledger=dict(counts[name]),reopen=evidence.get(name),
                                                recipes={}))
            record['recipes'][key] = rows
    return dict(commit=PIN,inputs={k:dict(path=p,sha256=d) for k,(p,d) in SOURCES.items()},
                plans=plans)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    print(json.dumps(audit(cli.parse_args().directory),indent=1))
