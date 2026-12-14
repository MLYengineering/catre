"""Offline cross-check of the generated R21 pack, using the existing reader."""
from pathlib import Path
import sys,struct,json,hashlib
import numpy as np
from catpart.geometry.export import export_mesh_with_faces

def verify(folder):
    meta=json.loads((folder/'Quellen.json').read_text())
    i=meta['offset']
    raw={}
    for k,target in zip('ABCD',(25,27,27,26)):
        data=raw[k]=(folder/(k+'.CATPart')).read_bytes()
        value=struct.unpack_from('<d',data,i)[0]
        if value!=target or hashlib.sha256(data).hexdigest()!=meta['files'][k]: raise ValueError(k)
        _,v,t,_=export_mesh_with_faces(data)
        h=float(np.ptp(np.asarray(v)[:,2]))
        if abs(h-25)>0.001: raise ValueError('unexpected height')
        print(k,'field',value,'stored mesh Z',h)
    for k,l in [('A','C'),('B','D')]:
        changes=[j for j,(a,b) in enumerate(zip(raw[k],raw[l])) if a!=b]
        if len(raw[k])!=len(raw[l]) or changes!=[i+6]: raise ValueError(changes)
        print(k,l,'one byte changed',changes)
if __name__=='__main__':verify(Path(sys.argv[1]))
