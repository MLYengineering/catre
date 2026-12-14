"""Generate offline R21 control pairs and run local structural checks. Never sends files."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from catpart.cli import build_inspect_report
from catpart.fitness.invariants import check_invariants
from catpart.geometry.export import export_mesh_with_faces
from catpart.rewrite import rewrite_file
from catre.r21_trial import variant, dimensions, require
from catre.spec_stream import generate, validate, parse
from catre.construct import Block
from verify_construct import BASE, OTHER, STALE

CASES = (
    ('01_B',STALE,Block(180,100,27),'Pad_Base'),
    ('02_H',STALE,Block(180,100,29),'Pad_Base'),
    ('03_Q',STALE,Block(190,110,29),'Pad_Base'),
    ('04_O',OTHER,Block(120,70,12),'Pad_Rectangular'),
    ('05_P',OTHER,Block(130,80,14),'Pad_Rectangular'),
)


def read_source(digest):
    source = ROOT/'work'/('extra' if digest==OTHER else 'h002')/(digest+'.CATPart')
    raw = source.read_bytes()
    require(sha256(raw).hexdigest()==digest,'wrong source')
    return raw


def verify(path, target):
    data = path.read_bytes()
    status = build_inspect_report(path)
    err = check_invariants(status)
    require(not err and status['magic']=='V5_CFV2' and status['containers'],str(err))
    require(dimensions(data,parse(data))==target,'reopen mismatch')
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)/'roundtrip.CATPart'
        rewrite_file(path,tmp)
        require(data==tmp.read_bytes(),'upstream rewrite mismatch')
    _,vertices,_,_ = export_mesh_with_faces(data)
    extent = [round(float(max(v)-min(v)),6) for v in zip(*vertices)]
    return dict(invariants_pass=True,upstream_roundtrip=True,containers=len(status['containers']),
                stored_mesh_bbox_mm=extent,version=status['detected_version'],size=len(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    native = args.out/'Testteile'
    native.mkdir()
    stats = {}
    demo = generate(Block(140,80,16))
    info = validate(demo)
    (args.out/'specification.osmx').write_bytes(demo)
    stats['no_template_fragment'] = dict(bytes=len(demo),sha256=sha256(demo).hexdigest(),
                                         dimensions=info['dimensions_mm'],is_catpart=False)
    with (args.out/'Ergebnisse.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csvout = csv.writer(f,delimiter=';')
        csvout.writerow(['Fall','Feature','Soll X/Y/Z mm','CATIA Release SP','Update-Modus',
                         'Öffnet ohne Reparatur','Meldung','Auto-Update beim Öffnen','Pad vorher',
                         'Gemessen XYZ vorher','Update Ergebnis','Pad danach','Gemessen XYZ danach',
                         'Pad wieder geöffnet','Gemessen XYZ wieder geöffnet','Bemerkung'])
        for key,digest,block,alias in CASES:
            source = read_source(digest)
            data,result = variant(source,block)
            if key in ('01_B','04_O'):
                require(data==source,'control altered')
            else:
                require(data!=source,'missing change')
            path = native/(key+'.CATPart')
            path.write_bytes(data)
            result.update(verify(path,block))
            stats[key] = result
            print(key,result['size'],len(result['changed_offsets']),result['stored_mesh_bbox_mm'])
            csvout.writerow([key,alias,f'{block.width}/{block.depth}/{block.height}']+['']*13)
    for key in ('02_H','03_Q','05_P'):
        ref = '04_O' if key=='05_P' else '01_B'
        require(stats[key]['stored_mesh_bbox_mm']==stats[ref]['stored_mesh_bbox_mm'],
                'unexpected cache difference')
    for digest in (BASE,STALE,OTHER):
        b = read_source(digest)
        s = parse(b)
        block = dimensions(b,s)
        result,details = variant(b,block)
        require(result==b,'no-op mismatch')
        stats['null_'+digest[:8]] = dict(source_sha256=digest,objects=len(s.rows),
            highest_serial=max(e.serial for e in s.rows),types=len(s.types),
            range=[s.start,s.end],matching_display_rows=details['matching_display_rows'],
            byte_equal=True)
    (args.out/'checks.json').write_text(json.dumps(stats,indent=2)+'\n')
    (args.out/'SHA256.txt').write_text(''.join(f"{stats[k]['sha256']}  Testteile/{k}.CATPart\n"
                                             for k,_,_,_ in CASES))


if __name__=='__main__':
    main()
