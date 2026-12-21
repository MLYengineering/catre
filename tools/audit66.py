"""Matrix of six R21 source graphs with one changed driver."""
import json
from pathlib import Path

from catre.product import Identity
from catre.scope import need
from tools.regen66 import checked

SOURCE = Path(__file__).resolve().parents[1]/'examples/regeneration/m10.json'


def example(kind):
    source = json.loads(SOURCE.read_text())
    p = source['parameters']
    features = source['features']
    if kind=='Tapped':
        return source
    for key in ('thread','clearance'):
        del p[key]
    if kind in ('Pad','Through'):
        for key in ('cut','roof'):
            del p[key]
    if kind in ('Pad','Pocket'):
        del p['x'],p['y']
    if kind=='Pad':
        del p['pilot']
        features.pop()
    elif kind=='Pocket':
        features[1] = dict(kind='Pocket',diameter='pilot',depth='cut')
    else:
        f = features[1]
        f['kind'] = kind
        del f['thread_depth']
        if kind=='Through':
            del f['depth']
        if kind=='Counterbore':
            p.update(head=18,shoulder=5)
            f.update(head_diameter='head',head_depth='shoulder')
    return source


def audit():
    results = {}
    for i,kind in enumerate(('Pad','Pocket','Blind','Through','Counterbore','Tapped')):
        source = example(kind)
        ident = Identity(1797811200,16601+i)
        baseline,before = checked(source,ident)
        rebuilt,after = checked(source,ident,{'height':27})
        expected = ['height']
        if kind not in ('Pad','Through'):
            expected.append('cut')
            need(after['values_mm']['cut']==17,'roof changed')
        if kind=='Tapped':
            expected.append('thread')
            need(after['values_mm']['thread']==12,'clearance changed')
        need(baseline!=rebuilt and after['changed']==expected,'dependency discrepancy')
        results[kind] = dict(before=before,after=after)
    return results


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
