"""Optional independent cadmpeg comparison. Emit aggregate measurements only."""
import argparse
from collections import Counter
import json
from math import pi
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.scope import need, read_graph
from tools.mixed55 import Experiment
from tools import rebuild92, revisions85, spec91


def run(*args, expected=(0,)):
    result = subprocess.run(['cadmpeg',*args,'--json'],capture_output=True,timeout=90)
    need(result.returncode in expected,'cadmpeg command failed')
    report = json.loads(result.stdout)
    need(report['status']=='ok','cadmpeg refused command')
    return report


def measure(path):
    body, = run('measure',path)['measure']['bodies']
    check = run('check',path)
    issues = Counter(row['rule'] for row in check['check_report']['findings'])
    box = body['bbox']
    volume = body['volume']
    return dict(generator=check['generator'],faces=body['faces'],edges=body['edges'],
                vertices=body['vertices'],closed=[s['closed'] for s in body['shells']],
                bounds_mm=[[box[side][axis] for axis in 'xyz'] for side in ('min','max')],
                area_mm2=round(body['area']['value'],6),volume_status=volume['status'],
                volume_reason=volume.get('reason'),findings=dict(sorted(issues.items())),
                volume_candidates_mm3={r['reading']:round(r['value'],6)
                                       for r in volume.get('candidates',[])})


def compare(left,right):
    geometry = run('diff',left,right,'--geometry',expected=(0,1))
    design = run('diff',left,right,'--design',expected=(0,1))['design']
    return dict(geometry=geometry['verdict'],design=design['verdict'],
                reasons=[r['code'] for r in design['inconclusive_reasons']],
                features=len(design['features']['matched']),
                parameters=len(design['parameters']['matched']))


def profiles(path):
    """Report the feature path separately from a CADIR extrusion profile selection."""
    raw = path.read_bytes()
    e = Experiment(raw)
    scopes = read_graph(read_regions(raw)[23].payload)[0]
    ids = revisions85.headers(e)
    dump = subprocess.run(['cadmpeg','dump',path],capture_output=True,timeout=90,check=True)
    features = json.loads(dump.stdout)['design']['features']
    extrudes = {}
    for feature in features:
        op = feature['definition']['operation']
        if op['kind']=='extrude':
            serial = int(feature['id'].rsplit('-',1)[1])
            extrudes[serial] = op['value']['profile']['picks']['kind']
    paths = []
    for step in e.chain:
        op = step.operation
        profile = e.fields(op)['Profile']
        members,rest = indexed(e.rows[profile].data,e.w,'ProfileList')
        scope, = [s for s in scopes.values() if s.feature==op]
        inputs = [scopes[i].feature for i in scope.inputs]
        need(not rest and members==[(step.sketch,ids[step.sketch])] and
             e.owners[profile]==op and inputs==[i for i in (step.prior,step.sketch)
                                                if i is not None],'inconsistent profile')
        paths.append(dict(operation=op,profile=profile,sketch=step.sketch,
                          sketch_id=ids[step.sketch],inputs=inputs,scope=scope.serial,
                          body=scope.body,picks=extrudes[op]))
    return paths


def inputs(folder, temp):
    source, target = revisions85.PAIRS['version']
    original = spec91.checked(folder,source)
    candidate = rebuild92.build(original)
    files = {}
    for key,raw in [('v1',original),('candidate',candidate),('v2',spec91.checked(folder,target))]:
        files[key] = temp/(key+'.CATPart')
        files[key].write_bytes(raw)
    return files


def audit(folder):
    with TemporaryDirectory() as temp:
        files = inputs(folder,Path(temp))
        measurements = {k:measure(p) for k,p in files.items()}
        paths = {k:profiles(p) for k,p in files.items()}
        comparisons = {k:compare(files[k],files['candidate']) for k in ('v1','v2')}
    # Four outside walls and the through bore grow. Fixed-depth walls do not.
    return dict(expected_area_delta_mm2=round(6*(2*(150+100)+2*pi*10),6),
                expected_volume_delta_mm3=round(6*(150*100-pi*10**2),6),
                measurements=measurements,against_candidate=comparisons,profiles=paths)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    print(json.dumps(audit(cli.parse_args().directory),indent=2))
