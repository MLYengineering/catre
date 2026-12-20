"""Compare a single external observation, or replay two tagged radius fields on known bytes.

Copy this file and expected.json together. Python standard library only.
This script deliberately has no CATPart decoder. The fixture hash selects a test, never a parse.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys


def unique(pairs):
    result = dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError('duplicate key')
    return result


def same(a,b):
    if type(b) is list:
        return type(a) is list and len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if type(b) is dict:
        return type(a) is dict and a.keys()==b.keys() and all(same(a[k],b[k]) for k in b)
    if type(b) in (float,int):
        return type(a) in (float,int) and a==b
    return type(a) is type(b) and a==b


def check(row,expected,field):
    if type(row) is not dict:
        raise ValueError('one JSON object required')
    h = row.get('sha256')
    if not isinstance(h,str) or h not in expected:
        raise ValueError('unknown SHA-256')
    case = expected[h]
    if field not in case:
        raise ValueError('no expectation for this field')
    if 'abstain' in row:
        if set(row)!={'sha256','abstain'} or not isinstance(row['abstain'],str) or not row['abstain'].strip():
            raise ValueError('abstentions must contain only a hash and a reason')
        print('UNRESOLVED',case['case'],field)
        return 2
    if field not in row or not same(row[field],case[field]):
        print('MISMATCH',case['case'],field)
        return 1
    print('MATCH',case['case'],field)
    return 0


def replay(raw,expected):
    h = sha256(raw).hexdigest()
    cases = expected.get(h,{}).get('radii')
    if not cases:
        raise ValueError('no tagged radius spans for this hash')
    for item in cases:
        for field in ('length','circle'):
            a,b = item[field+'_span']
            if not (0<=a<b<=len(raw) and b-a==9 and raw[a]==230 and
                    struct.unpack_from('<d',raw,a+1)[0]==item[field+'_mm']):
                print('MISMATCH',item['constraint'],field)
                return 1
    print('VERIFIED',len(cases)*2,'tagged values',h)
    return 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('field',choices=('profiles','radii','replay'))
    cli.add_argument('input',type=Path)
    args = cli.parse_args()
    expected = json.loads(Path(__file__).with_name('expected.json').read_bytes(),
                          object_pairs_hook=unique)['by_sha256']
    try:
        raw = args.input.read_bytes()
        if args.field=='replay':
            return replay(raw,expected)
        return check(json.loads(raw,object_pairs_hook=unique),expected,args.field)
    except (ValueError,OSError) as exc:
        cli.error(str(exc))


if __name__=='__main__':
    sys.exit(main())
