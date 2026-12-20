"""Offline rejection tests on complete generated controls. Never export perturbed documents."""
from collections import Counter
import json
from hashlib import sha256
from pathlib import Path
from random import Random

from catre.check_document import read_regions
from catre.mounting import compile_design, inspect, parse_design
from catre.product import Identity
from catre.scope import need
from tools.audit52 import SINGLE, SOURCE


def generated():
    simple,full = [parse_design(p.read_text()) for p in (SINGLE,SOURCE)]
    for name,d,nonce,mode in [('K12',simple,45000,dict(positioned=True)),
                              ('K12_Six',full,45009,dict(positioned=True)),
                              ('K11',full,43000,dict(radial_chain=True)),
                              ('K10',full,43000,{})]:
        yield name,compile_design(d,Identity(1797760000+int(name=='K12_Six')*9,nonce),**mode)[0]


def panel(raw):
    regions = read_regions(raw)
    for i,r in regions.items():
        yield 'payload_midpoint' if r.kind==2 else 'directory_midpoint',i,r.offset+len(r.payload)//2,1
    for i in (16,20,23,36):
        r = regions[i]
        for j in (r.offset,r.offset+len(r.payload)-1):
            yield 'boundary',i,j,128
    for i in (0,8,12,16,63,len(raw)-36,len(raw)-12,len(raw)-1):
        yield 'envelope',None,i,1
    rng = Random(53)
    for i in rng.sample(range(64,len(raw)-36),24):
        yield 'seeded',None,i,1 << rng.randrange(8)


def probe(raw):
    counts = Counter()
    accepted = []
    for group,region,pos,bit in panel(raw):
        data = raw[:pos]+bytes([raw[pos]^bit])+raw[pos+1:]
        counts[group]+=1
        try:
            inspect(data)
        except ValueError:
            continue
        accepted.append([region,pos,bit])
    # Each shorter prefix is a separate input, including a zero length file.
    for i in range(len(raw)):
        try:
            inspect(raw[:i])
        except ValueError:
            continue
        raise ValueError(f'accepted truncation at {i}')
    return dict(sha256=sha256(raw).hexdigest(),bytes=len(raw),prefixes_rejected=len(raw),
                flips=dict(counts),accepted=accepted)


def run():
    data = {}
    for name,raw in generated():
        row = probe(raw)
        need(not row['accepted'],'accepted a perturbed fixture')
        data[name] = row
    return data


if __name__=='__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
