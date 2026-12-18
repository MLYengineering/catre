"""Generate Q1, Q2, Z1, K1, K2, K3, K4 or K5 with Python's file-open audit hooks enabled. Run with python -I -S."""
from pathlib import Path
import sys
import time
import secrets
from hashlib import sha256
import json

root = Path(__file__).resolve().parents[1]
source = root/'catre'
runtime = Path(sys.base_prefix).resolve()
out = Path(sys.argv[1]).resolve()
if out.name not in ('Q1.CATPart','Q2.CATPart','Z1.CATPart','K1.CATPart','K2.CATPart','K3.CATPart','K4.CATPart','K5.CATPart'):
    raise ValueError('expected Q1.CATPart, Q2.CATPart, Z1.CATPart, K1.CATPart, K2.CATPart, K3.CATPart, K4.CATPart or K5.CATPart in a new output directory')
out.parent.mkdir(parents=True,exist_ok=True)
sys.dont_write_bytecode=True
sys.path.insert(0,str(root))
reads=set()


def audit(event,args):
    if event!='open':
        return
    path = args[0]
    if not isinstance(path,(bytes,str)):
        raise RuntimeError('unexpected fd access')
    file = Path(path.decode() if isinstance(path,bytes) else path).resolve()
    if file==out and args[1]=='x':
        return
    if not (file.is_relative_to(runtime) or file.is_relative_to(source)):
        raise RuntimeError('unexpected input path')
    if file.suffix not in ('.py','.pyc','.so','.pyd'):
        raise RuntimeError('unexpected non-code input')
    reads.add(file.name)


sys.addaudithook(audit)
from catre.document import create, Block, Identity
from catre.check_document import verify
uid = Identity(int(time.time())-1,0x1000+secrets.randbelow(0xf000))
if out.name=='K5.CATPart':
    from catre.design import Design,Sketch,Operation
    design=Design([Sketch('outline','rectangle',(140,80)),Sketch('window','rectangle',(60,30))],
                  [Operation('base','Pad','outline',None,16),
                   Operation('cut','Pocket','window','base.ResultOUT',10)])
    data,report=design.compile(uid)
elif out.name=='K4.CATPart':
    from catre.design import Design,Sketch,Operation
    design=Design([Sketch('outline','rectangle',(140,80)),Sketch('bore','circle',(15,),30,-10),
                   Sketch('offset','circle',(10,),-30,10)],
                  [Operation('base','Pad','outline',None,16),
                   Operation('recess','Pocket','bore','base.ResultOUT',12),
                   Operation('second','Pocket','offset','recess.ResultOUT',16)])
    data,report=design.compile(uid)
elif out.name in ('K2.CATPart','K3.CATPart'):
    center=(30,-10) if out.name=='K3.CATPart' else (0,0)
    from catre.design import Design,Sketch,Operation
    design=Design([Sketch('outline','rectangle',(140,80)),Sketch('bore','circle',(15,),*center)],
                  [Operation('base','Pad','outline',None,16),
                   Operation('recess','Pocket','bore','base.ResultOUT',12)])
    data,report=design.compile(uid)
elif out.name=='K1.CATPart':
    from catre.k1 import create_k1,Plate
    from catre.check_k1 import verify_k1
    data=create_k1(Plate(Block(140,80,16),15),uid)
    verify_k1(data)
elif out.name=='Z1.CATPart':
    from catre.z1 import create_z1,verify_z1,Cylinder
    data=create_z1(Cylinder(30,40),uid)
    verify_z1(data)
elif out.name=='Q2.CATPart':
    from catre.q2 import create_q2,verify_q2
    data=create_q2(Block(140,80,16),uid)
    verify_q2(data)
else:
    data=create(Block(140,80,16),out.name,uid)
    verify(data)
with out.open('xb') as f:
    f.write(data)
print(json.dumps(dict(sha256=sha256(data).hexdigest(),identity=vars(uid),
                      code_only_open_policy=True,isolated=bool(sys.flags.isolated),
                      no_site=bool(sys.flags.no_site),file_open_names=sorted(reads)),indent=2))
