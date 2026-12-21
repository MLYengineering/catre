"""Read the H-065 cylinder radius and compare the two cadmpeg STEP surfaces.

Standard library only. Restricted to the published files and simple STEP syntax.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import pack, unpack, unpack_from


def compare(raw,step,record):
    if sha256(raw).hexdigest()!=record['sha256']:
        raise ValueError('wrong input digest')
    start = record['wall']['allocation']
    if raw[start:start+4]!=bytes.fromhex('b2032852'):
        raise ValueError('unexpected cylinder header')
    pos = start+5+3*8+1+2*8
    radius, = unpack_from('<d',raw,pos)
    rounded, = unpack('<f',pack('<f',radius))
    radii = [float(s) for s in re.findall(
        r"CYLINDRICAL_SURFACE\s*\(\s*''\s*,\s*#\d+\s*,\s*([0-9.Ee+\-]+)\s*\)",step)]
    if radius!=record['wall']['radius'] or len(radii)!=2:
        raise ValueError('unexpected source radius or STEP layout')
    return dict(span=[pos,pos+8],radius_mm=radius,step_mm=radii,binary32_mm=rounded,
                exact=radii==[radius]*2,matches_binary32=radii==[rounded]*2)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part',type=Path)
    parser.add_argument('step',type=Path)
    parser.add_argument('--case',default='base')
    args = parser.parse_args()
    state = Path(__file__).resolve().parents[2]/'state/h065.json'
    row = json.loads(state.read_text())['cases'][args.case]
    print(json.dumps(compare(args.part.read_bytes(),args.step.read_text('ascii'),row),indent=2))
