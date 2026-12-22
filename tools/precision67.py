"""Diagnose K16 cylinder and arc precision. Inconsistent samples stay temporary."""
import argparse
import json
from pathlib import Path
from struct import pack, unpack_from
import subprocess
from tempfile import TemporaryDirectory

from catre.display import uncached
from catre.scope import need
from examples.interop.k16_radius import compare
from tools.k16 import CASES, build, check, read_regions

FACE = bytes.fromhex('1a003333')
ARC = bytes.fromhex('12003337')


def locate(raw,row):
    display = read_regions(raw)[36]
    wall = row['wall']
    radius = wall['radius']
    start = wall['allocation']+46
    need(unpack_from('<d',raw,start)[0]==radius,'wrong CGM radius')
    spans = {}
    for kind,marker,count,sign in [('face',FACE,2,-1),('arc',ARC,4,1)]:
        data = display.payload
        need(data.count(marker)==count,'record count')
        spans[kind] = []
        p = 0
        for _ in range(count):
            marker_pos = data.index(marker,p)
            if kind=='face':
                tag, = unpack_from('<I',data,marker_pos-4)
                need(tag==wall['faces'][len(spans[kind])]['tag'],'face tag')
            p = marker_pos+len(marker)+(20 if kind=='face' else 12)
            need(data[p:p+4]==pack('>f',sign*radius),'display radius')
            spans[kind].append(display.offset+p)
    return dict(cgm=start,**spans)


def altered(raw,spans,kind,radius):
    out = bytearray(raw)
    for pos in spans[kind]:
        out[pos:pos+4] = pack('>f',-radius if kind=='face' else radius)
    return bytes(out)


def dump(exe,path):
    proc = subprocess.run([exe,'dump',str(path)],check=True,capture_output=True,timeout=60)
    data = json.loads(proc.stdout)
    geo = data['geometry']
    def radii(key,kind):
        values = [v['geometry']['value'] for v in geo[key] if v['geometry']['kind']=='solved']
        return [v['radius'] for v in values if v['kind']==kind]
    return dict(bodies=len(geo['bodies']),faces=radii('surfaces','cylinder'),
                arcs=radii('curves','circle'))


def trial(exe,folder,case,raw,row,spans):
    path = folder/(case+'.CATPart')
    path.write_bytes(raw)
    step = folder/(case+'.step')
    base = dump(exe,path)
    subprocess.run([exe,'convert','--limits','service',str(path),'-o',str(step)],
                   check=True,capture_output=True,timeout=60)
    probe = compare(raw,step.read_text('ascii'),row)
    source = row['wall']['radius']
    rounded = probe['binary32_mm']
    need(rounded!=source and base==dict(bodies=1,faces=[rounded]*2,arcs=[rounded]*4)
         and probe['step_mm']==base['faces'],'unexpected radius path')
    test = round(source*64)/64
    need(test!=rounded,'need distinct control')
    controls = {}
    for key in ('face','arc'):
        path.write_bytes(altered(raw,spans,key,test))
        control = controls[key] = dump(exe,path)
        expected = dict(base)
        expected[key+'s'] = [test]*len(base[key+'s'])
        need(control==expected,'unexpected coupling '+key)
    bare = uncached(read_regions(raw))
    need(read_regions(bare)[20].payload==read_regions(raw)[20].payload,'CGM changed')
    path.write_bytes(bare)
    missing = dump(exe,path)
    need(missing==dict(bodies=0,faces=[],arcs=[]),'different fallback')
    return dict(cadir=base,step_mm=probe['step_mm'],control_mm=test,
                altered=controls,uncached_bodies=missing['bodies'])


def audit(readers):
    versions = {}
    for exe in readers:
        version = subprocess.check_output([exe,'--version'],text=True,timeout=10).strip()
        need(version not in versions,'duplicate reader version')
        versions[version] = exe
    results = {}
    for key in CASES:
        raw = build(key)
        row = check(raw)
        spans = locate(raw,row)
        tests = {}
        for version,exe in versions.items():
            with TemporaryDirectory() as tmp:
                tests[version] = trial(exe,Path(tmp),key,raw,row,spans)
        results[key] = dict(sha256=row['sha256'],source_mm=row['wall']['radius'],
                            starts=spans,readers=tests)
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('readers',nargs='+')
    print(json.dumps(audit(parser.parse_args().readers),indent=2))
