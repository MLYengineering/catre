"""H-146: inputs for five tests of the second session that are meant to be able to fail.

Mixed parts: the specification of an edited part with the solid and the display of the original, under one
identity. They ask whether CATIA rebuilds a feature from the specification when only the number changed.

Sweep parts: the K5.13 plate with values that no shipped part has. They ask whether the generator is a
function of its dimensions.

The values of the patch test: lengths whose eight bytes as a little-endian double are plain ASCII, so
that a macro can find and replace them in a file that CATIA wrote, whatever the code page of the machine.

This module builds parts and records. It never starts CATIA.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

from tools import k513, profile98
from catre.product import Identity
from tools.twin96 import Refused, need

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h146.json'
PAIRS = json.loads((ROOT/'state/h144.json').read_text(encoding='ascii'))['cases']
EPOCH = 1798588800
BLOCK = (140., 80., 16.)
# Radius and depth of the pocket, in mm. None of them is in a shipped part.
SWEEP = ((12.345, 3.21), (0.75, 0.5), (39.5, 15.9), (17.0625, 7.3), (1.0, 15.5), (33.333, 0.125),
         (2.5, 9.999), (25.4, 12.7))
# What the generator refuses offline. Kept as a finding: these are not sent.
REFUSED = ((39.999, 15.999), (0.001, 0.001))


@dataclass(frozen=True)
class Patch:
    """One part that the macro builds, saves and changes on disk."""
    key: str
    build: str          # the statement that builds it, with {old} for the value
    access: dict        # how the value is read back and set, as in state/h144.json
    count: int          # how many occurrences of the old bytes are replaced, from the start of the file
    half: bool = False  # also look for half the value: a diameter may be kept as a radius

    def volume(self, value):
        return {'p_identity': lambda v: 100*60*20., 'p_pad': lambda v: 100*60*v,
                'p_pocket': lambda v: 120*80*20-math.pi*12**2*v,
                'p_radius1': lambda v: 120*80*20-math.pi*v**2*8, 'p_radius2': lambda v: 120*80*20-math.pi*v**2*8,
                'p_hole': lambda v: 100*60*20-math.pi*(v/2)**2*10}[self.key](value)


def _length(feature, member, old, new):
    return dict(kind='feature_length', feature=feature, member=member, from_mm=old, to_mm=new)


def _radius(old, new):
    return dict(kind='sketch_radius', feature='Pocket_Circle', from_mm=old, to_mm=new)


PATCHES = (
    # The control: copied by the same routine with nothing replaced.
    Patch('p_identity', 'Set Pad = Slab(doc, -50.0, -30.0, 50.0, 30.0, {old}, "Block")',
          _length('Pad_Block', 'FirstLimit.Dimension', 20.0, 20.0), 0),
    Patch('p_pad', 'Set Pad = Slab(doc, -50.0, -30.0, 50.0, 30.0, {old}, "Block")',
          _length('Pad_Block', 'FirstLimit.Dimension', 23.4375, 27.4375), 1),
    Patch('p_pocket', 'Set Pocket = Plate(doc, 60.0, 40.0, 20.0, 12.0, {old})',
          _length('Pocket_Circle', 'FirstLimit.Dimension', 6.3125, 9.5625), 1),
    Patch('p_radius1', 'Set Pocket = Plate(doc, 60.0, 40.0, 20.0, {old}, 8.0)', _radius(11.5625, 9.0625), 1),
    Patch('p_radius2', 'Set Pocket = Plate(doc, 60.0, 40.0, 20.0, {old}, 8.0)', _radius(11.5625, 9.0625), 2),
    Patch('p_hole', 'Set Pad = Base(doc)\nSet Hole = NewHole(doc, 0.0, 0.0, 10.0)\nHole.Diameter.Value = {old}',
          _length('Hole_Test', 'Diameter', 11.0625, 8.5625), 1, half=True),
)
PATCH = {p.key: p for p in PATCHES}


def double_hex(value):
    """The eight bytes of a length as CATIA keeps it, as hex. Only plain ASCII bytes are accepted."""
    raw = struct.pack('<d', float(value))
    need(all(b < 0x80 and b not in (10, 13) for b in raw), 'bytes_not_plain')
    return raw.hex()


def plate(radius, depth):
    """Predicted volume in mm3 and centroid in mm of a K5.13 plate: the pocket is cut from z 0."""
    w, d, h = BLOCK
    block, cut = w*d*h, math.pi*radius**2*depth
    return dict(volume_mm3=round(block-cut, 8), centroid_mm=[0., 0., round((block*h/2-cut*depth/2)/(block-cut), 9)])


def mixable():
    """The pairs whose solid shows the edit. A thread depth changes no mass and is left to its reading."""
    out = []
    for name, pair in PAIRS.items():
        old, new = pair['original'], pair['edited']
        if abs(old['volume_mm3']-new['volume_mm3']) > .1 or old['centroid_mm'] != new['centroid_mm']:
            out.append(name)
    return out


def mixed():
    """name -> (bytes, pair, growth of the display in bytes).

    The original of a pair with the specification of its edited part, both built under one identity of
    their own. The construction and its check from the other side are those of H-147: only the
    specification is copied, at equal width, and the result equals the edited part with the solid and the
    display of the original put back.
    """
    from catre.check_document import read_regions
    from tools import split147

    out = {}
    for name in mixable():
        pair = PAIRS[name]
        number = int(name[1:])
        ref = pair['original']
        uid = Identity(ref['epoch'], 14600+number, line_id=ref['line_id'])
        original = split147._build(pair, 'original', uid)
        edited = split147._build(pair, 'edited', uid)
        a, b = read_regions(original), read_regions(edited)
        made = split147._splice(original, a, b, (split147.SPEC,))
        growth = split147._verify(original, edited, made)
        need(made != original and made != edited and len(made) == len(original), 'not_mixed')
        out[f'M{number:02}_mixed.CATPart'] = (made, name, growth)
    return out


def sweep():
    """name -> (bytes, radius, depth)."""
    out = {}
    for i, (radius, depth) in enumerate(SWEEP, 1):
        raw = k513.build(radius, depth, Identity(EPOCH, 14700+i, line_id=k513.LINE_ID))[0]
        out[f'G{i}_plate.CATPart'] = (raw, radius, depth)
    return out


def refusals():
    out = []
    for radius, depth in REFUSED:
        try:
            k513.build(radius, depth)
        except ValueError as exc:
            out.append(dict(radius_mm=radius, depth_mm=depth, refused=str(exc)))
            continue
        raise Refused('refusal_gone')
    return out


def files():
    return {**{n: v[0] for n, v in mixed().items()}, **{n: v[0] for n, v in sweep().items()}}


def summary():
    rules = json.loads((ROOT/'state/h098_rules.json').read_text(encoding='utf8'))

    def row(raw):
        sig = profile98.signature(raw)
        return dict(bytes=len(raw), sha256=sha256(raw).hexdigest(),
                    profile98_violations=len(profile98.violations(rules, sig)),
                    profile98_checked=sum(profile98.checked(rules, sig).values()))

    made = mixed()
    return dict(
        schema='catre.bold/1', hypothesis='H-146', status='open', catia_tested=False,
        mixed={name: dict(pair=pair, display_grows_by=growth, **row(raw)) for name, (raw, pair, growth) in made.items()},
        not_mixed=[n for n in PAIRS if n not in mixable()],
        sweep={name: dict(radius_mm=r, depth_mm=d, **plate(r, d), **row(raw)) for name, (raw, r, d) in sweep().items()},
        refused_offline=refusals(),
        patches={p.key: dict(access=p.access, replaced=p.count, also_half=p.half,
                             old_hex=double_hex(p.access['from_mm']), new_hex=double_hex(p.access['to_mm']),
                             volume_before_mm3=round(p.volume(p.access['from_mm']), 4),
                             volume_after_mm3=round(p.volume(p.access['to_mm']), 4)) for p in PATCHES})


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command', choices=('summary', 'record'))
    args = cli.parse_args(argv)
    try:
        found = summary()
    except Refused as exc:
        cli.error(str(exc))
    if args.command == 'record':
        RECORD.write_text(json.dumps(found, indent=2, allow_nan=False)+'\n', encoding='ascii')
    else:
        print(json.dumps(found, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
