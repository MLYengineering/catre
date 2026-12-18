"""H-043. Independent exact local rectangle model, not the CATIA solver."""
from fractions import Fraction as F
import json
from pathlib import Path
from random import Random
import sys
from catre.axis_constraints import axis_link,direction
from catre.centering import relationship
from catre.sketch_dimension import bindings
from catre.lineage import records
from catre.graph import decode
from catre.sections import direct
from catre.assembly import indexed
from catre.scope import need
from catre.check_document import read_regions
from catre.k5 import read_window
from catre.product import Identity
from catre.construct import Block
from catre.pocket import make_spec,Window


def eliminate(equations):
    """Return rank and, for full rank, the exact unique solution in this orientation."""
    a=[list(map(F,row)) for row in equations]
    r=0
    for j in range(8):
        pivot=next((k for k in range(r,len(a)) if a[k][j]),None)
        if pivot is None:continue
        a[r],a[pivot]=a[pivot],a[r]
        a[r]=[q/a[r][j] for q in a[r]]
        for k,row in enumerate(a):
            if k!=r and row[j]:
                a[k]=[q-row[j]*v for q,v in zip(row,a[r],strict=True)]
        r+=1
    need(not any(row[-1] for row in a[r:]),'contradictory equations')
    return r,([a[j][-1] for j in range(8)] if r==8 else None)


def system(p,sk=53):
    rows,w=records(p)
    constraints,_=indexed(rows[sk+1].data,w,'Constraints')
    def item(i):
        r=rows[i]
        return decode(p,r.offset,r.end,w)
    points=sorted(i for i,r in rows.items() if sk<i<sk+40 and r.kind=='2DPoint')
    need(len(points)==4,'four corners')
    def ends(line,coord):
        z=direct(rows[line].data,w)
        return [2*points.index(z[k])+coord for k in ('StartPoint','EndPoint')]
    axes={}
    eq={}
    dims={}
    for i,uid in constraints:
        need(uid==item(i).ident and i not in eq,'constraint ID')
        row=rows[i]
        t=[0]*9
        if row.data.startswith(bytes([52+w.index('_FtrList')])):
            line,param,_=bindings(row,w)
            axis=axes[line]
            start,end=ends(line,axis)
            sign=direction(p,rows[line])[axis]
            need(abs(sign)==1 and axis not in dims,'ambiguous dimensions')
            t[start],t[end]=-sign,sign
            t[8]=item(param).value
            dims[axis]=i
        else:
            try:
                kind,(line,axis),owner=axis_link(row,w)
            except ValueError:
                owner,(a,b,origin)=relationship(row,w)
                need(owner==sk and rows[origin].kind=='2DAxis_Origin' and
                     axes[a]==axes[b],'center relation')
                # Sum of the two transverse midpoints equals twice zero.
                for k in ends(a,1-axes[a])+ends(b,1-axes[b]):t[k]+=1
            else:
                need(owner==sk and kind in (49,50) and line not in axes,'axis binding')
                axes[line]=kind-49
                start,end=ends(line,1-axes[line])
                t[start],t[end]=-1,1
        eq[i]=t
    need(set(dims)=={0,1},'width and height required')
    coords=[F(x) for i in points for x in item(i).xy]
    need(all(sum(v*q for v,q in zip(row[:8],coords,strict=True))==row[8]
             for row in eq.values()),'coordinate residual')
    return eq,dims,coords


def resize(eq,dims,x,y):
    rhs={dims[0]:x,dims[1]:y}
    rank,values=eliminate([row[:8]+[rhs.get(i,row[8])] for i,row in eq.items()])
    need(rank==8,'free coordinates')
    xs,ys=values[::2],values[1::2]
    need(min(xs)==-max(xs) and min(ys)==-max(ys),'shifted')
    need(max(xs)-min(xs)==x and max(ys)-min(ys)==y,'size drift')
    need(len(set(zip(xs,ys)))==4 and len(set(xs))==len(set(ys))==2,'degenerate')
    return values


def run(root,count=256):
    p=read_regions((root/'K5_6.CATPart').read_bytes())[16].payload
    eq,dims,coords=system(p)
    rank,sol=eliminate(eq.values())
    need(sol==coords and rank==8,'solve failure')
    omitted={k:eliminate([v for j,v in eq.items() if k!=j])[0] for k in eq}
    need(set(omitted.values())=={7},'dependent condition')
    from zipfile import ZipFile
    with ZipFile(Path(__file__).resolve().parents[2]/'CATIA-K5.5-Skizzentest.zip') as archive:
        prior=read_regions(archive.read('K5_5.CATPart'))[16].payload
    old,_,_=system(prior)
    old_rank,_=eliminate(old.values())
    need(old_rank==6,'unexpected control rank')
    cases={}
    for path in sorted(root.glob('*.CATPart')):
        other=read_regions(path.read_bytes())[16].payload
        b=read_window(other).cutter
        target=resize(eq,dims,b.width,b.depth)
        actual=system(other)[2]
        need(actual==target,'mismatch with regenerated shape')
        cases[path.stem]=[float(x) for x in target]
    rng=Random(43)
    # Separate size changes on the original equation matrix from generated specifications.
    for i in range(count):
        x,y,z=rng.randint(1,1119)/8,rng.randint(1,639)/8,rng.randint(1,128)/8
        model=Window(Block(140,80,16),Block(x,y,z))
        uid=Identity(1797659500+i,39000+i,line_id=4096+128*i)
        spec=make_spec(model,identity=uid.sketch,shared=True,axis_constraints=True,
                       dimensions=True,centered=True)
        need(read_window(spec)==model,'specification roundtrip')
        matrix,_,actual=system(spec)
        need(eliminate(matrix.values())[1]==actual==resize(eq,dims,x,y),'regenerated solution')
    return dict(control_rank=old_rank,rank=rank,without_one=omitted,matrix=eq,dimensions=dims,
                corners_xy=cases,seed=43,additional_specifications=count,catia_solver=False)


if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])),indent=2))
