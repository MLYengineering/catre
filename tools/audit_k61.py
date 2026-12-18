"""Re-encode only the display stream of the previous release, with two controls."""
from pathlib import Path
import sys,json,hashlib,tempfile
from zipfile import ZipFile
from math import sin,pi
from audit_display import mesh_readback
from audit_next import mesh_data
from audit_q2 import build_inspect_report,check_invariants,walk_catalog,plan_rewrite,rewrite_file
from catre.display import reencode
from catre.check_document import read_regions
from catre.advanced import verify
from catre.scope import need

ROOT=Path(__file__).resolve().parents[1]
def release(archives,out):
    expected=json.loads((ROOT/'state/release_k67.json').read_text())
    out.mkdir(exist_ok=False,parents=True)
    records={}
    with ZipFile(archives/'CATIA-K6-K7-Testpaket.zip') as archive:
        for code in ('K6A','K6B'):
            old=archive.read(code+'.CATPart')
            need(hashlib.sha256(old).hexdigest()==expected[code]['sha256'],'source mismatch')
            before=read_regions(old)
            variants=[('fans',code+'_1',48)]
            if code=='K6A':variants.append(('compact','K6A_32',32))
            for variant,name,sides in variants:
                data=reencode(old,variant)
                path=out/(name+'.CATPart')
                path.write_bytes(data)
                report=verify(path.read_bytes())
                r=read_regions(data)
                different=[i for i in r if r[i].payload!=before[i].payload]
                need(different==[36],'more than one stream changed')
                need(reencode(data,'original')==old,'irreversible')
                catalog,ok=walk_catalog(data[int.from_bytes(data[8:12],'big'):],resync=False)
                need(ok and len(catalog)==39 and not check_invariants(build_inspect_report(path))
                     and not plan_rewrite(data).gaps,'directory invariants')
                with tempfile.TemporaryDirectory() as td:
                    fresh=Path(td)/path.name
                    rewrite_file(path,fresh)
                    need(fresh.read_bytes()==data,'roundtrip')
                mesh=mesh_readback(data)
                exact=mesh_data(data)==mesh_data(old)
                need(exact==(sides==48) and not mesh['warnings'],'unexpected export')
                vol=16*(140*80-60*30-50*sides*sin(2*pi/sides))
                need(abs(mesh['volume_mm3']-vol)<.01,'polygonal volume')
                records[name]=dict(source=code,sha256=report['sha256'],source_sha256=expected[code]['sha256'],
                     changed_payloads=different,mesh=mesh,same_oriented_triangles=exact,roundtrip=True,
                     restores_original=True,novoviewer_tested=False,catia_tested=False,
                     model_stream_sha256={i:hashlib.sha256(r[i].payload).hexdigest() for i in (16,20,23)})
    with ZipFile(archives/'CATIA-K5.1-Anzeigetest.zip') as z:
        control=z.read('Weitere_Modelle/K1_1.CATPart')
        sha=hashlib.sha256(control).hexdigest()
        need(sha==json.loads((ROOT/'state/release_k51.json').read_text())['K1']['sha256'],'wrong control')
        (out/'K1_1.CATPart').write_bytes(control)
        records['K1_1']=dict(sha256=sha,mesh=mesh_readback(control),source='K5.1')
    return records
if __name__=='__main__':print(json.dumps(release(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
