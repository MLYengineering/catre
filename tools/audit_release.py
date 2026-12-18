"""Check actual shipped ZIPs against the logical plans and their STEP controls."""
from pathlib import Path
import tempfile,json,hashlib,sys
from zipfile import ZipFile
from catre.design import Design,Identity
from catre.check_document import verify
from catre.scope import need
import audit_q2,audit_k1,audit_z1,audit_k4,audit_k5
import cadquery as cq
ROOT=Path(__file__).resolve().parents[1]

def compare(directory):
    report={}
    for code in ('Q1','Q2','Z1','K1','K2','K3','K4','K5'):
        with ZipFile(directory/f'CATIA-{code}-Oeffnungstest.zip') as z:
            need(z.testzip() is None,'damaged archive')
            for line in z.read('SHA256.txt').decode().splitlines():
                digest,name=line.split(None,1)
                need(hashlib.sha256(z.read(name)).hexdigest()==digest,'wrong archive member')
            raw=z.read(code+'.CATPart')
            if code=='Q1':
                report[code]=verify(raw)
                continue
            if code in ('K3','K4','K5'):
                proof=json.loads((ROOT/f'state/{code.lower()}.json').read_text())['generation.json']
            else:
                proof=json.loads((ROOT/'state/graph_examples.json').read_text())[code]
            plan=Design.from_dict(json.loads((ROOT/f'examples/graph/{code}.json').read_text()))
            fresh,m=plan.compile(Identity(**proof['identity']))
            need(fresh==raw and m['sha256']==proof['sha256'],'release mismatch')
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/(code+'.CATPart')
                p.write_bytes(raw)
                ctrl=p.with_suffix('.step')
                if code+'-Kontrolle.step' in z.namelist(): ctrl.write_bytes(z.read(code+'-Kontrolle.step'))
                exported=Path(td)/'reconstructed.step'
                if code in ('Q2','Z1'):
                    audit=(audit_q2 if code=='Q2' else audit_z1).audit(p,exported)
                elif code=='K5':
                    audit=audit_k5.audit(p,exported)
                elif code=='K4':
                    audit=audit_k4.audit(p,exported)
                else:
                    audit=audit_k1.audit(p,exported,blind=code!='K1')
                ref=plan.reference()
                differences=[]
                for path in (ctrl,exported):
                    if not path.exists():
                        differences.append(None)
                        continue
                    shape=cq.importers.importStep(str(path)).val()
                    need(shape.isValid() and len(shape.Solids())==1,'invalid solid')
                    delta=shape.cut(ref).Volume()+ref.cut(shape).Volume()
                    need(abs(delta)<1e-5 and abs(shape.Volume()-ref.Volume())<1e-5,'shape mismatch')
                    differences.append(delta)
                report[code]=dict(m,byte_equal=True,bytes=len(raw),volume_mm3=ref.Volume(),
                    control_difference_mm3=differences[0],reconstruction_difference_mm3=differences[1],
                    parser_roundtrip=audit['roundtrip'])
    return report

if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1])),indent=2))
