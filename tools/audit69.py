"""Measure ANGLE defaults on the two R21 controls and exercise K17 hypotheses."""
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys
from tempfile import TemporaryDirectory

from catre.scope import need
from catre.spec_stream import ref
from tools import k17,table61
from tools.mixed55 import Experiment
from tools.roster48 import DEV


def angle_default(e,op):
    marker = table61.token(e,op,'BottomType',{'82e8d41c3781fe':'observed control'})
    limit = e.link(op,'StartLimit','HoleLimit')
    angle = e.link(limit,'BottomAngle','ANGLE')
    row = e.rows[angle]
    prefix = bytes.fromhex('849682')+ref(e.w,'ANGLE')+b'\xe6'
    p = row.end-10
    need(row.role=='Angle' and e.s[p-len(prefix):p]==prefix and
         e.s[p+8:row.end]==bytes.fromhex('8149'),'unexpected angle')
    degrees, = unpack_from('<d',e.s,p)
    need(degrees==120,'unexpected default')
    return dict(hole=op,marker=marker['span'],angle_ea=angle,
                angle_deg=degrees,span=[e.base+p,e.base+p+8])


def audit(folder):
    samples = {}
    for digest,_,_ in DEV[3:5]:
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest,'wrong dev input')
        e = Experiment(raw)
        rows = [angle_default(e,op) for op in sorted(e.group('Hole'))]
        need(len(rows)==5,'expected five controls')
        samples[digest] = rows
    with TemporaryDirectory() as tmp:
        pairs = k17.controls(Path(tmp))
    return dict(dev=samples,step=pairs,native_limit='unresolved')


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
