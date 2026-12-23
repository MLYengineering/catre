"""H-115. Trace a through Hole's moving fields. Edits are limited to generated K20."""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import copysign, pi, sin, tau
from pathlib import Path
from struct import pack, unpack, unpack_from

from catre.bore56 import PLANE, POINT, SECTION, data_packet
from catre.cgm_check import counted, decode_targets, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.display import uncached, with_display
from catre.pocket import Pair, Plate
from catre.scope import allocations, need, read_graph
from catre.spec_stream import ref
from tools import k19, k20, lineage70, solver77
from tools.mixed55 import Experiment

EPS = 1e-8


@dataclass(frozen=True)
class Field:
    name: str
    owner: int  # specification serial or CGM tag
    start: int  # absolute file offset
    fmt: str = 'd'

    def encode(self, signed, radius, axis):
        if self.name == 'offset':
            value = abs(signed)
        elif self.name in ('low', 'high'):
            wall = signed + radius if axis == 0 else signed
            value = wall + (-.001 if self.name == 'low' else .001)
        elif self.name == 'seam':
            # The two periodic trim lines meet at u=0 and u=2πr.
            value = abs((signed + sin(tau*radius/radius)*radius) - signed)
        else:
            value = signed
        return pack('<'+self.fmt, value)


def packet(e, serial, header, count):
    data, base = e.value(serial)
    key = ref(e.w, 'DataBloc') + (b'\xd5\x40' if header == PLANE else b'\xd5\x3d')
    values, start, _ = data_packet(data, key, header, count)
    return values, base+start+len(header)


class Geometry:
    def __init__(self, regions):
        scope, self.cells, _ = read_graph(regions[23].payload)
        self.scopes = {s.feature: s for s in scope.values()}
        need(len(self.scopes) == len(scope), 'ambiguous feature scope')
        cgm = regions[20]
        self.book = objects(cgm.payload)
        self.end = {r.tag: cgm.offset+r.end for r in allocations(cgm.payload)}

    def target(self, feature, kind):
        scope = self.scopes[feature]
        targets = []
        for n in scope.nodes:
            cell = self.cells[n]
            d = cell.details
            need(cell.owner == scope.serial and d[-9:-5] == b'\x01\x00\x04\x00'
                 and d[-1] == 0, 'cell target')
            tag = int.from_bytes(d[-5:-1], 'little')
            if self.book[tag][0] == kind:
                targets.append(tag)
        need(len(targets) == 1, 'ambiguous chart target')
        return targets[0]

    def incidence(self, edge):
        (_, _, a, b), _ = decode_targets(edge, payload(self.book, edge, 94), 4)
        need(a != b, 'repeated endpoint')
        refs, values = [], []
        for endpoint in (a, b):
            pair, data = counted(endpoint, payload(self.book, endpoint, 6))
            v, k, w, j = unpack('<dIdI', data)
            need(k == j == 1 and v == w, 'endpoint parameter')
            refs.append(pair)
            values.append(v)
        need(refs[0] == refs[1] and values[0] < values[1], 'endpoint references')
        mapping, line = refs[0]
        return mapping, line, values

    def axis(self, serial, direction):
        mapping, line, span = self.incidence(self.target(serial, 94))
        need(tuple(span) == unpack_from('<2d', payload(self.book, line, 14), 56), 'axis interval')
        need(counted(mapping, payload(self.book, mapping, 36))[0] == [line]
             and unpack_from('<3d', payload(self.book, line, 14), 24) == direction, 'axis direction')
        return line

    def frame(self, sketch, xy, section):
        origin, u, v = sketch['axes']
        face = self.target(sketch['support'], 95)
        plane = counted(face, payload(self.book, face, 95))[0][0]
        vertex = self.target(origin, 93)
        (use,), _ = decode_targets(vertex, payload(self.book, vertex, 93), 1)
        (point,), _ = counted(use, payload(self.book, use, 5))
        x, y, z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
        a, b, mode = (z, x, 0xf3) if section else (x, y, 0xee)
        need(unpack_from('<B2d', payload(self.book, plane, 39), 24) == (mode, 1, 1),
             'support orientation')
        tags = [(plane, 39), (point, 2), (self.axis(u, a), 14), (self.axis(v, b), 14)]
        sites = {}
        for name, (tag, kind) in zip(('plane', 'origin', 'u', 'v'), tags, strict=True):
            data = payload(self.book, tag, kind)
            need(unpack_from('<3d', data) == (*xy, 0), 'chart '+name)
            sites[name] = (tag, self.end[tag]-len(data))
        return sites

    def rims(self, stage, xy, radius, height):
        """One shared circle or two half circles per planar opening."""
        sites = {}
        wall, = stage['faces']
        trims = {edge: curve for face in wall['faces'] for _, loop in face_cycles(self.book, face)
                 for edge, _, _, curve, _ in loop}
        for row in stage['replacements']:
            loop = row['added_loop']
            refs, _ = counted(loop, payload(self.book, loop, 98))
            a, e, b, f, plane = refs
            dx, dy, z, kind, su, sv = unpack_from('<3dB2d', payload(self.book, plane, 39))
            need((dx, dy, kind, su, sv) == (0, 0, 0xee, 1, 1) and z in (0, height)
                 and sorted((e, f)) == row['edges'], 'opening support')
            name = 'entry' if z == 0 else 'exit'
            spans = []
            for curve, edge in ((a, e), (b, f)):
                (support,), data = decode_targets(curve, payload(self.book, curve, 25), 1)
                x, y, r, lo, hi, sense, _ = unpack('<5dBd', data)
                need(support == plane and sense == 1 and (x, y) == xy and abs(r-radius) < EPS,
                     name+' rim')
                mapping, chart, (s, t) = self.incidence(edge)
                map_type, body = self.book[mapping]
                curves, tail = counted(mapping, body)
                need((map_type, len(tail)) in ((35, 83), (36, 51)) and chart == curve
                     and len(curves) == 2 and set(curves) == {curve, trims[edge]}, 'rim mapping')
                need(lo-EPS <= s < t <= hi+EPS and abs(t-s-pi*r) < EPS, 'half arc')
                spans.append((s, t))
            first, last = sorted(spans)
            need(abs(first[1]-last[0]) < EPS and name not in sites, 'opening coverage')
            sites[name] = [(tag, self.end[tag]-49) for tag in sorted({a, b})]
        need(set(sites) == {'entry', 'exit'}, 'two openings required')
        return sites

    def seam(self, wall):
        """Locate the periodic type 36 map by its two distinct trim lines."""
        uses = {}
        for face in wall['faces']:
            (surface, loop), = face_cycles(self.book, face)
            need(surface == wall['surface'], 'wall surface')
            for edge, _, _, curve, _ in loop:
                uses.setdefault(edge, set()).add(curve)
        (edge, lines), = [(i, s) for i, s in uses.items() if len(s) == 2]
        mapping, line, _ = self.incidence(edge)
        need(line in lines, 'seam endpoints')
        refs, data = counted(mapping, payload(self.book, mapping, 36))
        need(len(data) == 51 and data[:3] == b'\x0a\x01\x00' and set(refs) == lines, 'seam map')
        return [Field('seam', mapping, self.end[mapping]-n) for n in (32, 8)]


def locate(raw):
    """Read the unique through cut. Free points have no offset fields."""
    e = Experiment(raw)
    need(len(e.chain) >= 2, 'missing Hole')
    stages = lineage70.trace(raw, after_pocket=e.chain[1].kind == 'Pocket')['stages']
    stage, = [s for s in stages if len(s['replacements']) == 2]
    _, cut = e.hole(stage['hole'], stage['section'])
    sketches = solver77.Sketches(e.s, e.base)
    pos, sec = (sketches.inspect(stage[k]) for k in ('position', 'section'))
    point = cut['point']['ea']
    xy, start = packet(e, point, POINT, 2)
    plane, _ = packet(e, pos['support'], PLANE, 9)
    frame, base = packet(e, sec['support'], SECTION, 9)
    need(plane == (1, 0, 0, 0, 1, 0, 0, 0, 0) and frame == (0, 0, 1, 1, 0, 0, *xy, 0)
         and raw[base:base+6] == b'\xe8\xe8\xe7\xe7\xe8\xe8', 'sketch frames')
    sites = {}
    for name, owner, at in [('point', point, start), ('section', sec['support'], base+6)]:
        need(raw[at:at+18] == b''.join(b'\xe6'+pack('<d', v) for v in xy), 'fixed coordinate')
        sites[name] = (owner, at+1)
    wall, = stage['faces']
    radius, height = cut['diameter']['mm']/2, cut['length']['mm']
    geo = Geometry(read_regions(raw))
    fixed = geo.frame(pos, (0, 0), False)
    sites.update(geo.frame(sec, xy, True))
    tag = wall['surface']
    sites['wall'] = (tag, geo.end[tag]-len(payload(geo.book, tag, 40)))
    rims = geo.rims(stage, xy, radius, height)
    body = geo.scopes[stage['section']].body
    _, box = counted(body, payload(geo.book, body, 91))
    need(len(box) == 31 and box[:5] == b'\x01\x00\x00\x00\x01', 'section bounds')
    bounds = geo.end[body]-26
    need(raw[bounds:bounds+16] == pack('<4f', xy[0]+radius-.001, xy[0]+radius+.001,
                                       xy[1]-.001, xy[1]+.001), 'section box')
    tool = geo.scopes[stage['hole']].body
    _, tool_box = counted(tool, payload(geo.book, tool, 91))
    tool_bounds = None
    need(len(tool_box) in (7, 31) and tool_box[4] == int(len(tool_box) == 31), 'tool bounds')
    if tool_box[4]:
        x, y = xy
        need(len(tool_box) == 31 and tool_box[5:21] == pack(
            '<4f', x-radius-.1, x+radius+.1, y-radius-.1, y+radius+.1), 'tool box')
        tool_bounds = (tool, geo.end[tool]-26)
    info = dict(hole=stage['hole'], xy=xy, radius=radius, fixed=fixed, sites=sites,
                tool_bounds=tool_bounds,
                rims=rims, bounds=(body, bounds), constraints=pos['constraints'])
    if not pos['constraints']:
        return info, {}
    need(pos['types'] == [33, 33] and tool_bounds is None and all(len(v) == 1 for v in rims.values()),
         'K20 layout')
    _, horizontal, vertical = pos['axes']
    plans = {}
    for d in pos['dimensions']:
        datum, target = d['targets']
        axis = (vertical, horizontal).index(datum)
        need(target == point and d['mm'] == abs(xy[axis]) >= .01, 'offset identity')
        fields = [Field('offset', d['length'], d['span'][0])]
        for name, (owner, at) in sites.items():
            step = 9 if name in ('point', 'section') else 8
            fields.append(Field(name, owner, at+axis*step))
        for name, ((curve, at),) in rims.items():
            fields.append(Field(name, curve, at+axis*8))
        for j, name in enumerate(('low', 'high')):
            fields.append(Field(name, body, bounds+8*axis+4*j, 'f'))
        if axis:
            fields.extend(geo.seam(wall))
        end = 0
        for field in sorted(fields, key=lambda f: f.start):
            old = field.encode(xy[axis], radius, axis)
            need(end <= field.start and raw[field.start:field.start+len(old)] == old,
                 'source '+field.name)
            end = field.start+len(old)
        plans[d['constraint']] = (axis, fields)
    return info, plans


def move(raw, constraint, mm):
    """Fixed-width model edit of a canonical synthetic K20, followed by redisplay."""
    need(type(constraint) is int and type(mm) in (float, int) and .01 <= mm <= 100000,
         'invalid distance')
    info, plans = locate(raw)
    need(constraint in plans, 'expected a bound position constraint')
    # This guard replays the source only. No target is generated by the edit.
    pocket, hole, _, _ = k19.read(raw, positioned=True)
    axis, fields = plans[constraint]
    signed = copysign(mm, info['xy'][axis])
    new = replace(hole, **{'xy'[axis]: signed})
    Pair((pocket, Plate(pocket.base, new.diameter/2, None, new.x, new.y)))
    patched = bytearray(raw)
    for field in fields:
        value = field.encode(signed, info['radius'], axis)
        patched[field.start:field.start+len(value)] = value
    before = read_regions(bytes(patched))
    edited = with_display(uncached(before), variant='curved')
    after = read_regions(edited)
    # Triangulation may change the display length and move later streams.
    delta = len(after[36].payload) - len(before[36].payload)
    need(len(edited) == len(raw)+delta and before.keys() == after.keys(), 'container size')
    for key, old in before.items():
        shift = delta if old.offset > before[36].offset else 0
        data = after[36].payload if key == 36 else old.payload
        need(after[key] == replace(old, offset=old.offset+shift, payload=data), 'unrelated region')
    return edited


def controls(raw, edited, fields):
    """Leave exactly one changed scalar behind. Test the locator without a cold replay."""
    rejected = []
    for field in fields:
        a = field.start
        b = a + (4 if field.fmt == 'f' else 8)
        if raw[a:b] == edited[a:b]:
            continue
        try:
            locate(edited[:a]+raw[a:b]+edited[b:])
        except ValueError as exc:
            rejected.append([field.name, a, str(exc)])
        else:
            raise ValueError('missed stale '+field.name)
    return rejected


def synthetic():
    from catre.construct import Block
    from catre.product import Identity
    from catre.through63 import Through

    report = {}
    for case in [*k20.CASES, 'relocated']:
        if case == 'relocated':
            raw = k20.create(Plate(Block(180, 100, 25), 15, 10), Through(35.25, 35.25, 10),
                            Identity(1797811201, 25734, line_id=8000), positioned=True)
        else:
            raw = k20.build(case)
        info, plans = locate(raw)
        runs = []
        for key, (axis, fields) in plans.items():
            old = abs(info['xy'][axis])
            need(move(raw, key, old) == raw, 'no-op')
            values = [(30.125, 1.375)[axis]] if case == 'relocated' else [old-5]
            if case == 'base' and axis == 1:
                values.extend([.125, 44.998])
            for mm in values:
                edited = move(raw, key, mm)
                need(edited == k20.drive(raw, key, mm), 'cold build mismatch')
                need(move(edited, key, old) == raw, 'inverse')
                before, after = read_regions(raw), read_regions(edited)
                changed = [i for i in before if before[i].payload != after[i].payload]
                need(changed == [16, 20, 36], 'unexpected payload change')
                result = dict(constraint=key, mm=mm, changed=changed,
                              display_delta=len(edited)-len(raw),
                              sha256=sha256(edited).hexdigest())
                if case == 'base' and mm != 44.998:
                    result['stale'] = controls(raw, edited, fields)
                runs.append(result)
        report[case] = dict(source=sha256(raw).hexdigest(), runs=runs)
        if case == 'base':
            report[case]['locations'] = info
    return report


def native(folder):
    result = {}
    for digest, _, _ in solver77.DEV[3:5]:
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest() == digest, 'development digest')
        info, plans = locate(raw)
        need(not plans, 'unexpected native driver')
        result[digest] = info
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local SHA-named H-048 plate saves')
    args = cli.parse_args()
    print(json.dumps(dict(k20=synthetic(), native=native(args.directory), catia_tested=False),
                     indent=1, allow_nan=False))
