"""H-198: where a sketch, a plane, an axis lies in the part. From the rows alone, and from the stored geometry.

    python3 -m tools.place198 show PART.CATPart            every sketch, plane and axis system, with its rule
    python3 -m tools.place198 check PART.CATPart           rows against rows, and rows against the stored solid
    python3 -m tools.place198 sketch --plane zx --offset 20 [--turn AXIS DEGREES]     the numbers a writer stores
    python3 -m tools.place198 measure                      all public parts, needs the local index of H-187

    part = Part.read(path)
    frame(part, sketch)     Frame(o, h, v, n)      P = o + x h + y v, n = h x v
    plane(part, serial)     Plane(p, n, u, v)      from the values that define it. part.geometry(serial): as stored
    axis(part, serial)      Line(p, d)
    axes(part, serial)      Frame of an axis system
    natural(p, n)           the frame CATIA gives a new sketch on the plane through p with normal n

Lengths are mm, angles degrees. It reads only.
"""
import argparse
from collections import Counter, defaultdict, namedtuple
import json
import math
from multiprocessing import Pool
from pathlib import Path
import struct

from tools import names190, profile98, rows187
from tools.names190 import Refused, demand, listed

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h198.json'
ERRORS = (rows187.Stop, Refused, struct.error, IndexError, KeyError, ValueError, TypeError)
SHORT = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}
NEAR = 1e-6                     # directions
CLOSE = 1e-3                    # mm
LEVEL = 1e-6                    # a normal this close to z takes h along x. Parts leave 3.0e-7 to 2.4e-4 open

Frame = namedtuple('Frame', 'o h v n')
Plane = namedtuple('Plane', 'p n u v', defaults=(None, None))
Line = namedtuple('Line', 'p d')
BASE = {'xy-plane': Plane((0., 0., 0.), (0., 0., 1.), (1., 0., 0.), (0., 1., 0.)),
        'yz-plane': Plane((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
        'zx-plane': Plane((0., 0., 0.), (0., 1., 0.), (0., 0., 1.), (1., 0., 0.))}
FACE = {'FeatureRSUR', 'FeatureFSUR'}
EDGE = {'FeatureREDGE', 'FeatureFEDGE', 'FeatureIntersectionEdge'}


# ---------------------------------------------------------------- vectors

def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]


def add(p, d, t=1.0):
    return tuple(x+t*y for x, y in zip(p, d))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def unit(a):
    n = math.sqrt(dot(a, a))
    demand(n > 1e-12, 'a direction of no length')
    return tuple(x/n for x in a)


def neg(a):
    return tuple(-x for x in a)


def far(a, b):
    return max(abs(x-y) for x, y in zip(a, b))


def apart(a, b):
    """How far two lines are from being one: mm, or a large number when they are not parallel."""
    if min(far(a.d, b.d), far(a.d, neg(b.d))) > NEAR:
        return 1e9
    x = cross(sub(a.p, b.p), b.d)
    return math.sqrt(dot(x, x))


def off(a, b):
    """The same for two planes, whatever side their normals point to."""
    return abs(dot(sub(a.p, b.p), b.n)) if min(far(a.n, b.n), far(a.n, neg(b.n))) < NEAR else 1e9


def rotate(a, axis, degrees):
    k, t = unit(axis), math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    x = cross(k, a)
    return tuple(c*a[i]+s*x[i]+(1-c)*dot(k, a)*k[i] for i in range(3))


# ---------------------------------------------------------------- what a writer computes

def natural(p, n):
    """Origin: the part origin dropped onto the plane. V: z dropped onto the plane. Level plane: H is x."""
    n = unit(n)
    o = tuple(dot(p, n)*x for x in n)
    if math.hypot(n[0], n[1]) < LEVEL:
        h = unit(add((1., 0., 0.), n, -n[0]))
        return Frame(o, h, cross(n, h), n)
    v = unit(add((0., 0., 1.), n, -n[2]))
    return Frame(o, cross(v, n), v, n)


def offset(plane, distance, reverse=False):
    """GSMPlaneOffset. Orientation 1 measures to the other side. The normal stays as it is, and so do u and v."""
    return Plane(add(plane.p, plane.n, -distance if reverse else distance), plane.n, plane.u, plane.v)


def turned(plane, line, degrees):
    """GSMPlaneAngle: about the line, by the right-hand rule along its direction."""
    return Plane(line.p, rotate(plane.n, line.d, degrees))


def numbers(plane, sense=1):
    """DataBloc of a sketch support on this plane: h, v, o. sense is GenerSense."""
    f = natural(plane.p, plane.n if sense == 1 else neg(plane.n))
    return [0.0+x for x in (*f.h, *f.v, *f.o)]


# ---------------------------------------------------------------- stored geometry

OF_E5 = {0xf4: 0x5b, 0x0c: 0x64, 0xf6: 0x5c, 0x08: 0x61, 0xfe: 0x5d, 0xff: 0x5e, 0x00: 0x5f, 0x0d: 0x05, 0x0a: 0x02,
         0x0b: 0x02, 0xc0: 0x24, 0xc8: 0x27, 0xc9: 0x28, 0x64: 0x0e, 0x09: 0x62, 0x0e: 0x06}


class Kernel:
    """CGMGeom as tagged records. Framing and payloads after sections 6, 7.7 and 9 of cadmpeg's format document:
    R19 writes E5, R20 B5 with the number in full, R21 and later a count of steps."""
    def __init__(self, data):
        self.book, self.form = {}, None
        starts = [j for a in (3, 0x13, 0x43, 0x53) if (j := data.find(bytes((0xe5, 0x0d, a, 0xc8, 0)), 0, 4200)) > 0]
        if starts:
            self.form, p = 'E5', min(starts)
            while data[p:p+2] == b'\xe5\x0d' and p+13 <= len(data):
                size, tag = struct.unpack_from('<H2xI', data, p+5)
                self.book[tag] = OF_E5.get(data[p+3], 0x100+data[p+3]), data[p+13:p+13+size]
                p += 13+size
            return
        starts = [j for lead in (b'\xb5\x03\x27', b'\xa8\x06\x7a', b'\xb2\x03\x27', b'\xb2\x13\x27') if (j := data.find(lead, 0, 4200)) > 0]
        demand(starts, 'no start of the geometry')
        p, tag = min(starts), 0
        p += 11*(data[p] == 0xa8)
        self.form = 'B5' if data[p] == 0xb5 else 'B2'
        while p+5 <= len(data):
            lead, flags, kind = data[p:p+3]
            if flags not in (3, 19, 131):
                break
            if 0xb2 <= lead <= 0xb5:
                width, at, size = lead-0xb1, p+4, data[p+3]
            elif 0xa5 <= lead <= 0xa8:
                width, at, size = lead-0xa4, p+7, int.from_bytes(data[p+3:p+7], 'little')
            else:
                break
            number, end = data[at:at+width], at+width+size
            if self.form == 'B5':
                tag = int.from_bytes(number, 'little')
                good = width == 4
            else:
                short = width == 1 and number[0] & 3 == 1
                step = number[0] >> 2 if short else int.from_bytes(number[1:], 'little')
                good = step and (short or width > 1 and number[0] == 4*(width-1))
                tag += step
            if not good or end > len(data):
                break
            self.book[tag] = kind, data[at+width:end]
            p = end

    def kind(self, tag):
        return self.book[tag][0] if tag in self.book else None

    def refs(self, tag, count=None):
        """What a record refers to. Without a count the first byte holds it."""
        demand(tag in self.book, 'no such record')
        data = self.book[tag][1]
        p, out = 0, []
        if count is None:
            count, p = (data[0]-0x80, 1) if data[0] & 0x80 else (1, 0)
        for _ in range(count):
            mask, p = data[p], p+1
            if self.form == 'B2':
                width = 0 if mask & 1 else mask >> 2
                n = mask >> 2 if mask & 1 else int.from_bytes(data[p:p+width], 'little')
                p += width
                out.append(tag+1+n if mask & 2 else tag-n)
            elif mask & 0x80:
                out.append(mask-0x80)
            else:
                n = 0
                for bit, shift in ((8, 0), (16, 8), (32, 16)):
                    if mask & bit:
                        n |= data[p] << shift
                        p += 1
                out.append(n)
        return out

    def plane(self, tag):
        demand(self.kind(tag) == 0x27, 'not a plane')
        data = self.book[tag][1]
        real = lambda at, n=1: struct.unpack_from(f'<{n}d', data, at)

        def masked(o, zero, at):
            axes = []
            for bit in range(6):
                axes.append(0.0 if zero >> bit & 1 else real(at)[0])
                at += 8*(not zero >> bit & 1)
            return o, tuple(axes[:3]), tuple(axes[3:])
        if self.form != 'B2':
            found = (real(1, 3), real(25, 3), real(49, 3)) if len(data) == 121 else masked(real(1, 3), data[25], 26)
        else:
            found = None
            if data[0] == 8 and 0x18 <= data[2] <= 0x1f:
                found = self._packed(data, data[1], (data[2]-0x18) << 4, 3, 0)
            elif data[0] & 0x8f == 0x84:
                found = self._packed(data, data[1], data[0] & 0x70, 2, 4)
            found = found or masked(real(0, 3), data[24], 25)
        o, u, v = found
        demand(far((dot(u, u), dot(v, v), dot(u, v)), (1, 1, 0)) < 1e-6, 'a plane not read')
        return Plane(o, cross(u, v), u, v)

    @staticmethod
    def _packed(data, mask, high, at, bounds):
        """One bit for each coordinate that is 0, and one that says the one left is 1."""
        held = []

        def take():
            nonlocal at
            at += 8
            demand(at <= len(data), 'plane')
            return struct.unpack_from('<d', data, at-8)[0]
        try:
            held.append(tuple(0.0 if mask >> i & 1 else take() for i in range(3)))
            for bits in (mask & 0x78, high | (mask & 0x80) >> 4):
                held.append(tuple(0.0 if bits >> 4+i & 1 else 1.0 if bits & 8 else take() for i in range(3)))
        except Refused:
            return None
        return held if at+8*bounds == len(data) else None

    def cylinder(self, tag):
        """Its axis and radius."""
        demand(self.kind(tag) == 0x28, 'not a cylinder')
        data = self.book[tag][1]
        if self.form != 'B2':
            o, u, v, r = (struct.unpack_from('<3d', data, at) for at in (1, 25, 49, 73))
            return Line(o, unit(cross(u, v))), r[0]
        o, mask, at, axes = struct.unpack_from('<3d', data), data[24], 25, []
        for bit in range(6):
            axes.append(0.0 if mask >> bit & 1 else struct.unpack_from('<d', data, at)[0])
            at += 8*(not mask >> bit & 1)
        demand(mask < 0x40 and abs(dot(axes[:3], axes[:3])-1) < 1e-6 and abs(dot(axes[3:], axes[3:])-1) < 1e-6, 'a cylinder not read')
        return Line(o, unit(cross(axes[:3], axes[3:]))), struct.unpack_from('<d', data, at)[0]

    def line(self, tag):
        demand(self.kind(tag) == 0x0e, 'not a line')
        v = struct.unpack_from('<6d', self.book[tag][1], self.form != 'B2')
        return Line(v[:3], unit(v[3:]))

    def edge(self, tag):
        """The line an edge lies on: first in its curve map, else in the vertices or incidences."""
        todo, seen = [(tag, 0)], set()
        while todo:
            t, depth = todo.pop(0)
            if t in seen or depth > 5:
                continue
            seen.add(t)
            kind = self.kind(t)
            if kind == 0x0e:
                return self.line(t)
            if kind in (0x24, 0x06, 0x05, 0x5d, 0x5e):
                count = 5 if kind == 0x5e else 1 if kind == 0x5d and self.form == 'B2' else None
                try:
                    found = self.refs(t, count)
                except (IndexError, Refused):
                    found = self.refs(t, 1)
                todo += [(x, depth+1) for x in found[:3] if self.kind(x) in (0x24, 0x0e) or kind in (0x5e, 0x5d, 0x05)]
        raise Refused('an edge that is no line')

    def point(self, vertex):
        roster = self.refs(vertex, 1 if self.form == 'B2' else None)[0]
        t = self.refs(roster)[0] if self.kind(roster) == 0x05 else roster
        data = self.book[t][1] if t in self.book else b''
        if self.kind(t) == 0x02:
            return struct.unpack_from('<3d', data, self.form != 'B2')
        if self.kind(t) in (0x04, 0x64):
            on = self.refs(t, 1 if self.form == 'B2' else None)[0]
            if self.kind(on) == 0x27 and 16 < len(data) < 22+(self.form != 'B2'):
                q, (a, b) = self.plane(on), struct.unpack('<2d', data[-16:])
                return add(add(q.p, q.u, a), q.v, b)
        raise Refused('a point on a curve')

    def face(self, tag):
        demand(self.kind(tag) == 0x5f, 'not a face')
        return self.plane(self.refs(tag)[0])

    def edges_of(self, face):
        """The edges of its loops."""
        out = set()
        for loop in self.refs(face)[1:]:
            out |= {e for e in self.refs(loop) if self.kind(e) == 0x5e}
        return out

    def shape(self, tag):
        """What a group is: Plane, Line, a point, or the three planes of an axis system."""
        demand(self.kind(tag) == 0x5b, 'no group')
        members = self.refs(tag)
        demand(len(members) == 1, 'a group of several')
        kind, inside = self.kind(members[0]), self.refs(members[0])
        if kind == 0x61:
            planes = [self.face(f) for f in inside]
            return planes[0] if len(planes) == 1 else planes
        if kind == 0x5c:
            demand(len(inside) == 1, 'a wire of several edges')
            return self.edge(inside[0])
        demand(kind == 0x64, 'another group')
        return tuple(self.point(inside[0]))


def kernel_tags(data):
    """CATMFBRP: {result number: [tags]}, {cell number: [tags]}. names190.history reads the rest and drops these."""
    u = lambda p, n: int.from_bytes(data[p:p+n], 'little')
    version, results, cells = u(0, 2), {}, {}

    def tags(p):
        count, found, p = u(p, 2), [], p+2
        for _ in range(count):
            four = u(p, 2) == 4
            if four:
                found.append(u(p+2, 4))
            p += 2+4*four
        return found
    p = 11 if version >= 16 else 7
    for kind, held in ((2, results), (3, cells)):
        count, p = u(p, 4), p+4
        for _ in range(count):
            demand(u(p, 2) == kind, 'history row')
            number, q = u(p+2, 4), p+10
            end = q+u(p+6, 4)
            if kind == 2:
                wide = 4 if version > 10 else 2
                q += 16
                q += wide+4*u(q, wide)
                q += 2+4*u(q, 2)
            else:
                q += 7+4*u(q+4, 2)
                q += 2+u(q, 2)
                q += 2+u(q, 2)
                q += 2 if version >= 15 else 1
                q += 2+4*u(q, 2)
            held[number], p = tags(q), end
    return results, cells


# ---------------------------------------------------------------- a part

class Part(names190.Part):
    """Rows by serial, the history, and the geometry beside them. `inputs` says where a definition gets what it
    refers to: 'rows' computes that too, 'stored' takes what the geometry holds and tests one definition alone."""
    inputs = 'rows'
    # A reader sets `held` to False. Then what the rows do not say is taken from the geometry CATIA stored, and `held` is True.
    held = None

    def __init__(self, rows, past=None, results=None, cells=None, kernel=None, unread=0):
        super().__init__(rows, past)
        self.result_tags, self.cell_tags, self.kernel, self.unread = results or {}, cells or {}, kernel, unread
        self._named, self._busy, self.loose = {}, set(), False

    @classmethod
    def read(cls, raw):
        if not isinstance(raw, (bytes, bytearray)):
            raw = Path(raw).read_bytes()
        streams = defaultdict(list)
        for e in profile98.catalog(raw)[0]:
            streams[e['type']].append(e['payload'])
        demand(len(streams['CATPrtCont']) == 1, 'one specification')
        return cls.of_spec(streams['CATPrtCont'][0], *(streams[n][0] if len(streams[n]) == 1 else None for n in ('CATMFBRP', 'CGMGeom')))

    @classmethod
    def of_spec(cls, spec, past=None, geometry=None):
        doc, rows, unread, early = rows187.Spec(spec), [], 0, []
        for i in range(len(doc.spans)):
            try:
                o, link, _, _ = doc.row(i)
            except ERRORS:
                unread += 1
                continue
            if o.get('opaque'):
                early.append((o, link))
                continue
            names190.exact(o, doc.data)
            for f in o['fields']:
                if f['type'] == 7 and f['value'] is None and f.get('places'):
                    f['value'] = SHORT.get(doc.data[f['places'][0]])
            if o.get('value') is None and 'value_at' in o:
                o['value'] = SHORT.get(doc.data[o['value_at']])
            rows.append((o, link))
        from tools import early_names
        rows += early_names.rows(early, doc.data)
        history = results = cells = kernel = None
        if past and geometry:
            try:
                history = names190.history(past)
                results, cells = kernel_tags(past)
                kernel = Kernel(geometry)
            except ERRORS:
                history = results = cells = kernel = None
        return cls(rows, history, results, cells, kernel, unread)

    def of_kind(self, *kinds):
        return [s for s, (o, _) in self.rows.items() if o['kind'] in kinds]

    def role(self, s):
        return self.rows[s][0]['role'] if s in self.rows else None

    def one(self, s, name):
        """A single object a field leads to."""
        found = listed(self.link(s, name))
        demand(len(found) == 1, f'{name} leads to {len(found)} objects')
        return found[0] if isinstance(found[0], int) else self.solid(found[0])

    def size(self, s, name=None):
        """The number a LENGTH, ANGLE or Real holds."""
        s = self.one(s, name) if name else s
        demand(s in self.rows and isinstance(self.rows[s][0].get('value'), (int, float)), f'{name} holds no number')
        return float(self.rows[s][0]['value'])

    def sign(self, s, name):
        v = self.value(s, name)
        return -1 if v == 0xffffffff else v

    def waits(self, s):
        """Is this feature or a length of it marked for an update? Then the solid may be older than the rows."""
        near = [s]+[self.link(self.link(s, n), 'Length') for n in ('EndLimit', 'StartLimit')]
        return any(self.rows[x][0]['flag'] & 4 for x in near if x in self.rows)

    # ---- stored

    def geometry(self, s, want=None):
        """Plane, Line, point (a tuple) or planes (a list), from the group that is the newest result of this object."""
        demand(self.kernel and s in self.result_of, 'no result in the history')
        tags = self.result_tags[self.result_of[s]]
        demand(len(tags) == 1, 'no single group')
        found = self.kernel.shape(tags[0])
        demand(want is None or type(found) is want, 'another sort of geometry')
        return found

    def cell(self, tree, scope=None):
        """The tag of a named face: in the result the name was resolved in, else in the newest that has it."""
        demand(self.past, 'no history')
        results = self.past['results']
        order = [n for n in [scope] if n in results]+sorted(results, reverse=True)
        for n in order:
            if n not in self._named:
                held = self._named[n] = {}
                for c in results[n]['cells']:
                    try:
                        name = self.cell_name(c)
                    except Refused:
                        continue
                    tags = self.cell_tags.get(c, ())
                    if len(tags) == 1 and self.kernel.kind(tags[0]) == 0x5f:
                        held[name] = tags[0]
            if tree in self._named[n]:
                return self._named[n][tree]
        raise Refused('the named face is in no result')

    def stored_face(self, selection):
        faces = self.faces_of(selection)
        demand(len(faces) == 1, 'not one face')
        return self.kernel.face(self.cell(faces[0], self.value(selection, 'CurrentResolveScopeInfo')))

    def stored_edge(self, selection):
        scope = self.value(selection, 'CurrentResolveScopeInfo')
        a, b = (self.cell(f, scope) for f in self.faces_of(selection))
        common = self.kernel.edges_of(a) & self.kernel.edges_of(b)
        demand(common, 'no common edge')
        lines = [self.kernel.edge(e) for e in sorted(common)]
        demand(all(apart(lines[0], x) < CLOSE for x in lines), 'two edges between the faces')
        return lines[0]

    # ---- features

    def grows(self, feature):
        """The direction of a Pad or Pocket, toward its EndLimit."""
        axis = self.one(feature, 'Direction')
        to = self.link(axis, 'Direction')
        rev = -1 if self.value(axis, 'Rev') else 1
        if self.kind(to) == 'Profile':
            return tuple(rev*x for x in frame(self, self.sketch_of(feature)).n)
        return tuple(rev*x for x in direction(self, to))

    def made_face(self, tree):
        """A face of a Pad or Pocket from its sketch and lengths. The normal points out of the material."""
        demand(tree[0] == 'E' and self.kind(tree[1]) in names190.PRISM and not isinstance(tree[2], tuple), 'face of another feature')
        feature, key = tree[1], tree[2]
        f, way = frame(self, self.sketch_of(feature)), self.grows(feature)
        cut = -1 if self.kind(feature) == 'Pocket' else 1
        if key in (names190.KEYS['end'], names190.KEYS['start']) and len(tree) == 3:
            end = key == names190.KEYS['end']
            demand(self.limit_types(feature)[not end] in (0, 1), 'a limit without a length')
            out = way if end else neg(way)
            n = f.n if dot(out, f.n) > 0 else neg(f.n)
            return Plane(add(f.o, out, self.size(self.one(feature, 'EndLimit' if end else 'StartLimit'), 'Length')), tuple(cut*x for x in n))
        demand(len(tree) == 4 and str(tree[3][2]).isdigit(), 'face not read')
        s = self.elements(self.sketch_of(feature)).get(int(tree[3][2]))
        v = self.value(s, 'DataBloc') if self.kind(s) == '2DLine' else None
        demand(v and None not in v, 'a side that is no plane')
        x, y = (v[i]+(v[4]+v[5])/2*v[2+i] for i in (0, 1))
        left = self.inside(self.sketch_of(feature), x-v[3]*1e-4, y+v[2]*1e-4)
        demand(left != self.inside(self.sketch_of(feature), x+v[3]*1e-4, y-v[2]*1e-4), 'a line with material on both sides')
        n = unit(cross(add(tuple(v[2]*c for c in f.h), f.v, v[3]), f.n))        # right of the line
        demand(abs(dot(way, f.n)) > 1-1e-9, 'sides that lean')
        return Plane(add(add(f.o, f.h, v[0]), f.v, v[1]), tuple((cut if left else -cut)*c for c in n))

    def inside(self, sketch, x, y):
        """Is this point within the profile: crossings of a ray with every element."""
        odd = False
        for s in self.elements(sketch).values():
            line = self._points(s)
            for (x1, y1), (x2, y2) in zip(line, line[1:]):
                if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1:
                    odd = not odd
        return odd


# ---------------------------------------------------------------- where things lie

def support(part, sketch):
    return part.one(sketch, 'AbsoluteAxis') if part.kind(sketch) == 'PRTSketch' else sketch


def frame(part, sketch):
    """A point (x, y) of the sketch is o + x h + y v. What the nine numbers say, for every sketch. Thirteen isolated
    sketches hold a v that is not at right angles to h. The geometry of CATIA keeps h there and squares v to it."""
    v = part.value(support(part, sketch), 'DataBloc')
    demand(isinstance(v, list) and len(v) == 9 and None not in v, 'nine numbers')
    h, w, o = tuple(v[:3]), tuple(v[3:6]), tuple(v[6:])
    demand(far((dot(h, h), dot(w, w)), (1, 1)) < 1e-6, 'directions that are not of length 1')
    if abs(dot(h, w)) > NEAR:
        w = unit(add(w, h, -dot(h, w)))
    return Frame(o, h, w, cross(h, w))


def _input(part, s, of, stored):
    """What a definition refers to, in the way this part is asked for it."""
    if part.inputs == 'stored':
        return stored()
    demand(s not in part._busy, 'a ring of definitions')
    part._busy.add(s)
    try:
        return of(part, s)
    finally:
        part._busy.discard(s)


def support_plane(part, s):
    """A plane, a flat face or a sketch something else is built on. A plane made from a face of a solid looks into
    the material, so the normal of a face is turned round here."""
    kind = part.kind(s)
    if kind in FACE:
        faces = part.faces_of(s)
        demand(len(faces) == 1, 'not one face')
        try:
            made = part.made_face(faces[0])
        except Refused:
            demand(part.inputs == 'stored', 'face of another feature')
            made = None
        if part.inputs == 'stored':
            held = part.stored_face(s)
            if made is None:
                part.loose = True               # the record of a face does not tell which side is out
                return held
            return Plane(held.p, held.n if dot(held.n, made.n) < 0 else neg(held.n))
        return Plane(made.p, neg(made.n))
    if kind == 'PRTSketch':
        f = frame(part, s)
        return Plane(f.o, f.n, f.h, f.v)
    return _input(part, s, plane, lambda: part.geometry(s, Plane))


def stored(part, s, want, why):
    """Where the rows do not say it: what the newest result of this object holds, if it is up to date."""
    demand(part.held is not None and part.inputs == 'rows' and (part.kind(s) or '').startswith('GSM') and not part.waits(s), why)
    try:
        found = part.geometry(s, want)
    except ERRORS as exc:
        raise Refused(why) from exc
    part.held = True
    return found


def plane(part, s):
    """A GSMPlane from its definition, without looking at the geometry."""
    if part.role(s) in BASE and part.kind(part.link(s, 'TypeObject')) == 'GSMInternal':
        return BASE[part.role(s)]
    if part.kind(s) != 'GSMPlane':
        return stored(part, s, Plane, 'not a plane')
    d = part.one(s, 'TypeObject')
    kind, rev = part.kind(d), part.value(d, 'Orientation') == 1
    if kind == 'GSMPlaneOffset':
        return offset(support_plane(part, part.one(d, 'RefPlane')), part.size(d, 'Distance'), rev)
    if kind == 'GSMPlaneOffsetPt':
        return Plane(point(part, part.one(d, 'RefPoint')), support_plane(part, part.one(d, 'RefPlane')).n)
    if kind == 'GSMPlaneAngle':
        return turned(support_plane(part, part.one(d, 'RefPlane')), axis(part, part.one(d, 'Direction')),
                      part.size(d, 'Angle')*(-1 if rev else 1))
    if kind == 'GSMPlaneNormal':
        line = axis(part, part.one(d, 'Curve'))
        return Plane(point(part, part.one(d, 'RefPoint')) if part.link(d, 'RefPoint') is not None else line.p, line.d)
    if kind == 'GSMPlaneTangent':
        return Plane(point(part, part.one(d, 'RefPoint')), support_plane(part, part.one(d, 'Support')).n)
    if kind == 'GSMPlane3Points':
        a, b, c = (point(part, part.one(d, f'Element{i}')) for i in (1, 2, 3))
        return Plane(a, unit(cross(sub(b, a), sub(c, a))))
    if kind == 'GSMPlane2Lines':
        a, b = (axis(part, part.one(d, f'Element{i}')) for i in (1, 2))
        n = cross(a.d, b.d)
        return Plane(a.p, unit(n if dot(n, n) > 1e-12 else cross(a.d, sub(b.p, a.p))))
    if kind == 'GSMPlane1Line1Pt':
        a, q = axis(part, part.one(d, 'Line')), point(part, part.one(d, 'RefPoint'))
        return Plane(a.p, unit(cross(a.d, sub(q, a.p))))
    if kind == 'GSMPlaneEquation':
        n = tuple(part.size(x) for x in listed(part.link(d, 'Ratio')))
        demand(part.link(d, 'RefAxis') is None, 'an equation in an axis system')
        through = part.link(d, 'RefPoint')
        p = point(part, through) if through is not None else tuple(x*part.size(d, 'Length')/math.sqrt(dot(n, n)) for x in unit(n))
        return Plane(p, unit(n))
    return stored(part, s, Plane, f'{kind} says nothing about its place')


def point(part, s):
    return _input(part, s, _point, lambda: part.geometry(s, tuple) if part.kind(s) != 'PRTSketch' else _point(part, s))


CORNERS = ('FeatureWIREFVERTEX', 'FeatureBORDERFVERTEX', 'FeatureFVERTEX')


def _ends(part, tree):
    """Where an element of a sketch, or a line, starts and ends in space."""
    demand(tree[0] == 'E' and len(tree) == 3 and not isinstance(tree[2], tuple), 'a corner of a curve that is not read')
    if part.kind(tree[1]) == 'GSMLine':
        d = part.one(tree[1], 'TypeObject')
        demand(part.kind(d) == 'GSMLinePtPt' and not any(part.link(d, n) is not None and abs(part.size(d, n)) > NEAR for n in ('Length1', 'Length2')), 'a corner of a line that is not read')
        return tuple(point(part, part.one(d, n)) for n in ('FirstPoint', 'SecondPoint'))
    demand(part.kind(tree[1]) in ('PRTSketch', 'Sketch') and str(tree[2]).isdigit(), 'a corner of a curve that is not read')
    def held(home):
        for s in part.owned.get(home, ()):
            yield s
            if (part.kind(s) or '').endswith('GeometrySet'):
                yield from held(s)
    found = [s for s in held(tree[1]) if (part.value(s, 'ReportName') or [None])[-1] == int(tree[2])]
    demand(len(found) == 1, 'a corner of a curve that its sketch does not hold once')
    f = frame(part, tree[1])
    if part.kind(found[0]) == '2DPoint':            # a point of the sketch itself
        v = part.value(found[0], 'DataBloc')
        demand(isinstance(v, list) and len(v) >= 2 and None not in v[:2], 'a point that is not read')
        line = [v, v]
    else:
        line = part._points(found[0])
    return tuple(add(add(f.o, f.h, x), f.v, y) for x, y in (line[0][:2], line[-1][:2]))


def corner(part, s):
    """A corner that was picked: a point of a sketch, where two curves of a sketch meet, the origin of an axis system, or where
    three flat faces meet. Each of 340 in half of the public designs lies on what CATIA made of it. Which end of a curve
    `_RelativeSens` means is not known: no public part shows it."""
    label = part.one(s, 'Label')
    if part.kind(label) == 'BrpBRedge':
        a, b = _ends(part, part.stored(part.link(label, '_Support')))
        demand(far(a, b) < NEAR, 'which end of a curve is meant is not known')
        return a
    demand(part.kind(label) == 'BrpVertex', 'not a point')
    trees = [part.stored(part.link(b, '_Support')) for b in listed(part.link(label, '_Supports'))]
    kinds = {part.kind(t[1]) for t in trees if t[0] == 'E' and isinstance(t[1], int)}
    demand(trees and all(t[0] == 'E' for t in trees), 'not a point')
    if kinds == {'AxisSystem'} and len({t[1] for t in trees}) == 1 and len(trees) == 3:
        return axes(part, trees[0][1]).o
    if len(trees) == 2:
        met = [a for a in _ends(part, trees[0]) for b in _ends(part, trees[1]) if far(a, b) < CLOSE]
        demand(len(met) == 1, 'two curves that do not meet at one end')
        return met[0]
    demand(len(trees) == 3, 'not a point')
    p, q, r = (part.made_face(t) for t in trees)
    space = dot(p.n, cross(q.n, r.n))
    demand(abs(space) > 1e-6, 'three faces that do not meet in a point')
    parts = (cross(q.n, r.n), dot(p.p, p.n)), (cross(r.n, p.n), dot(q.p, q.n)), (cross(p.n, q.n), dot(r.p, r.n))
    return tuple(sum(v[i]*k for v, k in parts)/space for i in range(3))


def _point(part, s):
    kind = part.kind(s)
    if kind in CORNERS:
        return corner(part, s)
    if kind == 'PRTSketch':                     # a sketch that holds one point
        at = [x for x in part.owned.get(s, ()) if part.kind(x) == '2DPoint' and not (part.value(x, 'MngFlgs') or [0])[0] & 1]
        demand(len(at) == 1, 'a sketch of several points')
        f, v = frame(part, s), part.value(at[0], 'DataBloc')
        return add(add(f.o, f.h, v[0]), f.v, v[1])
    if kind == '2DPoint':
        f, v = frame(part, part.rows[s][1]['owner']), part.value(s, 'DataBloc')
        return add(add(f.o, f.h, v[0]), f.v, v[1])
    if kind != 'GSMPoint':
        return stored(part, s, tuple, 'not a point')
    d = part.one(s, 'TypeObject')
    kind = part.kind(d)
    if kind == 'GSMPointCoord':
        v = [part.size(x) for x in listed(part.link(d, 'Values'))]
        o = point(part, part.one(d, 'RefPoint')) if part.link(d, 'RefPoint') is not None else None
        if part.link(d, 'RefAxis') is not None:
            a = axes(part, part.one(d, 'RefAxis'))
            return add(add(add(o or a.o, a.h, v[0]), a.v, v[1]), a.n, v[2])
        return add(o or (0., 0., 0.), v)
    if kind == 'GSMPointOnPlane':
        on, a = support_plane(part, part.one(d, 'Support')), direction(part, part.one(d, 'Direction'))
        x, y = (part.size(v) for v in listed(part.link(d, 'Values')))
        o = point(part, part.one(d, 'RefPoint')) if part.link(d, 'RefPoint') is not None else (0., 0., 0.)
        o = add(o, on.n, dot(sub(on.p, o), on.n))
        a = unit(add(a, on.n, -dot(a, on.n)))
        b = part.value(d, 'Position')
        b = unit(b) if b and None not in b else cross(on.n, a)
        return add(add(o, a, x), b, y)
    if kind == 'GSMPointBetween':
        demand(part.link(d, 'Support') is None and not part.value(d, 'Orientation'), 'between on a support')
        a, b = (point(part, part.one(d, n)) for n in ('FirstPoint', 'SecondPoint'))
        return add(a, sub(b, a), part.size(d, 'Ratio'))
    return stored(part, s, tuple, f'{kind} needs the geometry')


def axis(part, s):
    """A line with its sense: GSMLine, axis of a sketch, line of a sketch, axis of the part, edge of a solid."""
    kind = part.kind(s)
    if kind in EDGE:
        if part.inputs == 'stored':
            return part.stored_edge(s)
        a, b = (part.made_face(t) for t in part.faces_of(s))
        d = unit(cross(a.n, b.n))
        # a point on both planes
        c, (x, y) = dot(a.n, b.n), (dot(a.p, a.n), dot(b.p, b.n))
        return Line(add(tuple((x-c*y)/(1-c*c)*q for q in a.n), b.n, (y-c*x)/(1-c*c)), d)
    if kind == 'FeatureWIREREDGE':              # an element of a sketch, by its report number
        tree = part.stored(part.link(part.link(s, 'Label'), '_Support'))
        demand(tree[0] == 'E' and part.kind(tree[1]) == 'PRTSketch' and str(tree[2]).isdigit(), 'an edge of no sketch')
        at = [x for x in part.owned.get(tree[1], ()) if (part.value(x, 'ReportName') or [None])[-1] == int(tree[2])]
        demand(len(at) == 1 and part.kind(at[0]) == '2DLine', 'an edge that is no line')
        return axis(part, at[0])
    if kind in ('2DAxis_HDirection', '2DAxis_VDirection', '2DLine'):
        home = part.link(s, 'PlanarSupport') if kind != '2DLine' else part.rows[s][1]['owner']
        f = frame(part, home)
        if kind != '2DLine':
            return Line(f.o, f.h if kind == '2DAxis_HDirection' else f.v)
        v = part.value(s, 'DataBloc')
        return Line(add(add(f.o, f.h, v[0]), f.v, v[1]), unit(add(tuple(v[2]*x for x in f.h), f.v, v[3])))
    if kind == 'GSMAxisExplicit':
        n = part.value(s, 'AxisReferenceNumber')
        demand(n in (1, 2, 3), 'which axis')
        return Line((0., 0., 0.), tuple(float(i == n-1) for i in range(3)))
    return _input(part, s, _axis, lambda: part.geometry(s, Line))


def _middle(part, s):
    """The axis of a round wall that was picked, `FeatureAXIS`. Its `Support` is the wall: of a Pad or Pocket, then it runs through the
    middle of the arc along the way the feature grows, or of a Shaft or Groove, then it is the axis that turns about."""
    faces = part.faces_of(part.one(s, 'Support'))
    demand(len(faces) == 1, 'not one wall')
    tree = faces[0]
    demand(tree[0] == 'E' and isinstance(tree[1], int) and len(tree) == 4 and str(tree[3][2]).isdigit(), 'an axis of a wall that is not read')
    feature = tree[1]
    if part.kind(feature) in ('Shaft', 'Groove'):
        return turns(part, feature)
    home = part.sketch_of(feature)
    e = part.elements(home).get(int(tree[3][2]))
    v = part.value(e, 'DataBloc') if part.kind(e) == '2DCircle' else None
    demand(part.kind(feature) in names190.PRISM and v and None not in v[:2], 'an axis of a wall that is not round')
    f = frame(part, home)
    return Line(add(add(f.o, f.h, v[0]), f.v, v[1]), part.grows(feature))


def _axis(part, s):
    if part.kind(s) == 'FeatureAXIS':
        return _middle(part, s)
    if part.kind(s) != 'GSMLine':
        return stored(part, s, Line, 'not a line')
    d = part.one(s, 'TypeObject')
    kind, way = part.kind(d), -1 if part.value(d, 'Orientation') == 1 else 1
    if kind == 'GSMLinePtPt':
        a, b = (point(part, part.one(d, n)) for n in ('FirstPoint', 'SecondPoint'))
        return Line(a, unit(sub(b, a)))
    if kind == 'GSMLinePtDir':
        demand(part.link(d, 'Support') is None, 'a line on a support')
        return Line(point(part, part.one(d, 'RefPoint')), tuple(way*x for x in direction(part, part.one(d, 'Direction'))))
    if kind == 'GSMLineNormal':
        return Line(point(part, part.one(d, 'RefPoint')), tuple(way*x for x in support_plane(part, part.one(d, 'RefSkin')).n))
    if kind == 'GSMLineAngle':
        base, n = axis(part, part.one(d, 'Curve')), tuple(part.value(d, f'NormalPlane{c}') for c in 'XYZ')
        demand(None not in n, 'an angle without the normal it is turned about')
        return Line(point(part, part.one(d, 'RefPoint')), rotate(base.d, n, way*part.size(d, 'Angle')))
    return stored(part, s, Line, f'{kind} needs the geometry')


def turns(part, feature):
    """The axis of a Shaft or Groove: what its Axis names, or the one axis line in its sketch."""
    a = part.link(feature, 'Axis')
    to = part.link(a, 'Direction') if a is not None else None
    if to is not None:
        return axis(part, to)
    home = listed(part.link(part.link(feature, 'Profile'), 'ProfileList'))
    demand(len(home) == 1, 'no single sketch')
    lines = [x for x in part.owned.get(home[0], ()) if part.kind(x) == '2DLine' and (part.value(x, 'MngFlgs') or [0])[0] & 1]
    demand(len(lines) == 1, f'{len(lines)} axis lines')
    return axis(part, lines[0])


def direction(part, s):
    """A direction a feature uses, as a unit vector."""
    kind = part.kind(s)
    if kind == 'GSMDirection':
        to = part.link(s, 'ElementDir')
        if to is not None:
            return direction(part, part.one(s, 'ElementDir'))
        v = tuple(part.size(s, f'Ratio{c}') for c in 'XYZ')
        if part.link(s, 'RefAxis') is not None:
            a = axes(part, part.one(s, 'RefAxis'))
            v = add(add(tuple(v[0]*x for x in a.h), a.v, v[1]), a.n, v[2])
        return unit(v)
    if kind in ('GSMPlane', 'PRTSketch') or kind in FACE:
        return support_plane(part, s).n
    if kind == 'SketchSupport':
        return frame(part, s).n
    if kind == 'PullDir':
        return unit(tuple(part.value(s, f'{c}Vector') for c in 'XYZ'))
    return axis(part, s).d


def axes(part, s):
    """An axis system: what its twelve numbers say. v is the y axis, n the z axis."""
    v = [part.size(x) for x in listed(part.link(s, '_Coord'))]
    demand(part.kind(s) == 'AxisSystem' and len(v) == 12, 'twelve numbers')
    return Frame(tuple(v[:3]), *(unit(v[i:i+3]) for i in (3, 6, 9)))


# ---------------------------------------------------------------- what a sketch should hold

def uses(part):
    """{sketch: 'Sketch' or 'Profile'} of those that place a hole or draw its section."""
    return {x: name for h in part.of_kind('Hole') for name in ('Profile', 'Sketch') for x in listed(part.link(h, name)) if isinstance(x, int)}


def sort_of(part, sketch):
    """(where it lies, how it was placed, what for)."""
    s = support(part, sketch)
    to = listed(part.link(s, 'GenerElts')) or listed(part.link(s, 'SupportElts'))
    kind = part.kind(to[0]) if len(to) == 1 else None
    if kind == 'GSMPlane':
        d = part.kind(part.link(to[0], 'TypeObject'))
        on = part.role(to[0]) if part.role(to[0]) in BASE and d == 'GSMInternal' else d
    else:
        on = 'face' if kind in FACE else 'nothing' if not to else 'other'
    way = 'sliding' if part.link(s, 'GenerElts') is not None else 'positioned' if to else 'isolated'
    return on, way, {'Sketch': 'hole', 'Profile': 'hole section'}.get(uses(part).get(sketch), '')


def beneath(part, sketch):
    """The plane under a sketch and the normal the sketch has on it.

    On a plane: its normal times GenerSense. On a face: out of the material. There GenerSense says how this
    compares with the side the feature itself calls out, so it is -1 on what a Pocket cut."""
    s = support(part, sketch)
    to = listed(part.link(s, 'GenerElts')) or listed(part.link(s, 'SupportElts'))
    demand(len(to) == 1, 'no plane is named')
    sense = part.sign(s, 'GenerSense')
    if part.kind(to[0]) in FACE:
        faces = part.faces_of(to[0])
        demand(len(faces) == 1, 'not one face')
        made = part.made_face(faces[0])
        usual = -1 if part.kind(faces[0][1]) == 'Pocket' else 1
        return Plane(made.p, made.n if sense == usual else neg(made.n))
    demand(part.kind(to[0]) == 'GSMPlane', 'another support')
    under = plane(part, to[0])
    return Plane(under.p, under.n if sense == 1 else neg(under.n))


def expected(part, sketch):
    """The frame this sketch has if nobody turned or moved it, from the rows alone."""
    return natural(*beneath(part, sketch)[:2])


def compare(a, b):
    """Residuals between two frames: largest difference in a direction, distance from the plane, shift in it."""
    shift = sub(a.o, b.o)
    lift = dot(shift, b.n)
    return dict(turn=max(far(a.h, b.h), far(a.v, b.v)), tilt=far(a.n, b.n), lift=abs(lift),
                shift=math.sqrt(max(0.0, dot(shift, shift)-lift*lift)))


def charts(kernel, edge):
    """The planes an edge has a curve on."""
    found, steps = set(), {'B2': (1,)}.get(kernel.form, (None,))

    def refs(tag, counts):
        for count in counts:
            try:
                return kernel.refs(tag, count)
            except (Refused, IndexError):
                continue
        return []
    near = refs(edge, (5, None, 1) if kernel.form == 'B2' else (None,))
    maps = [x for x in near if kernel.kind(x) in (0x24, 0x25)]
    maps = maps or [y for x in near if kernel.kind(x) == 0x06 for y in refs(x, (None, 1)) if kernel.kind(y) in (0x24, 0x25)]
    for m in maps:
        for curve in refs(m, (None, 1)):
            if kernel.kind(curve) not in (0x27, 0x0e, None):
                found |= {x for x in refs(curve, steps) if kernel.kind(x) == 0x27}
    return found


def drawn_on(part, sketch):
    """Does the geometry hold the curves of this sketch on a plane with exactly its o, h and v? None: no curve."""
    demand(part.kernel and sketch in part.result_of, 'no result in the history')
    f, n, answers = frame(part, sketch), part.result_of[sketch], []
    for c in part.past['results'][n]['cells']:
        for t in part.cell_tags.get(c, ()):
            if part.kernel.kind(t) != 0x5e or part.past['cells'].get(c, {}).get('result') != n:
                continue
            planes = [part.kernel.plane(x) for x in charts(part.kernel, t)]
            if planes:
                answers.append(min(max(far(q.p, f.o)*NEAR/CLOSE, far(q.u, f.h), far(q.v, f.v)) for q in planes))
    return max(answers) if answers else None


def judge(part):
    """[(object, what was compared, residual, remark)]. A residual is mm, or a difference of unit vectors."""
    out = []
    for s in part.of_kind('PRTSketch'):
        try:
            f, (on, way, role) = frame(part, s), sort_of(part, s)
        except Refused as why:
            out.append((s, 'frame', None, str(why)))
            continue
        try:
            held = drawn_on(part, s)
            out.append((s, 'nine numbers against the stored plane of its curves', held, 'no curve' if held is None else ''))
        except ERRORS as why:
            out.append((s, 'nine numbers against the stored plane of its curves', None, str(why)))
        try:
            d = compare(f, expected(part, s))
            out.append((s, f'sketch on {on}, {way}', d['lift'] if d['tilt'] < NEAR else 1e9,
                        ', '.join([role]*bool(role)+['turned']*(d['turn'] > NEAR)+[f"moved {d['shift']:g}"]*(d['shift'] > CLOSE))))
        except ERRORS as why:
            out.append((s, f'sketch on {on}, {way}', None, str(why)))
    for s in part.of_kind('GSMPlane'):
        try:
            out.append((s, 'plane from its definition', off(plane(part, s), part.geometry(s, Plane)), ''))
        except ERRORS as why:
            out.append((s, 'plane from its definition', None, str(why)))
    for s in part.of_kind('AxisSystem'):
        try:
            a, g = axes(part, s), part.geometry(s, list)
            out.append((s, 'axis system', max([far(q.p, a.o) for q in g]+[far(q.n, x) for q, x in zip(g, (a.n, a.h, a.v))]), ''))
        except ERRORS as why:
            out.append((s, 'axis system', None, str(why)))
    for s in part.of_kind(*names190.PRISM):
        try:
            faces = part.faces(s)
        except Refused:
            continue
        for word, tree in faces.items():
            try:
                found = off(part.made_face(tree), part.kernel.face(part.cell(tree, part.result_of.get(s))))
                out.append((s, f'{word[0]} face', found, 'waits for an update' if part.waits(s) else ''))
            except ERRORS+(AttributeError,) as why:
                out.append((s, f'{word[0]} face', None, str(why)))
    return out


# ---------------------------------------------------------------- measured on public parts

class Tally(dict):
    """What was seen: rows, designs, producers, and the largest residual."""
    def add(self, label, who, residual=None):
        row = self.setdefault(label, [0, set(), set(), 0.0])
        row[0] += 1
        row[1].add(who['design_number'])
        row[2].add(who['producer'])
        if residual is not None and residual < 1e8:
            row[3] = max(row[3], residual)

    def plain(self, least=1):
        return {label: dict(rows=r[0], designs=len(r[1]), producers=len(r[2]), **({'residual': float(f'{r[3]:.1e}')} if r[3] else {}))
                for label, r in sorted(self.items()) if len(r[2]) >= least}


def near_vector(a, names):
    for name, x in names:
        for sign, text in ((1, '+'), (-1, '-')):
            if far(a, tuple(sign*c for c in x)) < NEAR:
                return text+name
    return 'other'


def hole_section(part, hole):
    """The frame of the section sketch of a hole, from the sketch that places it: the origin is its point, h runs
    along the drill, v is h of the placing sketch."""
    place = part.one(hole, 'Sketch')
    f, rev = frame(part, place), part.sign(hole, 'Rev')
    demand(rev in (1, -1), 'no Rev')
    h = tuple(-rev*x for x in f.n)
    return Frame(_point(part, place), h, f.h, cross(h, f.h))


def facts(part):
    """(label, residual) of everything that can be checked in one part."""
    out = []
    put = lambda *words, residual=None: out.append((' | '.join(str(w) for w in words if w != ''), residual))
    verdict = lambda r, limit=CLOSE: 'same' if r < limit else 'other'
    for s in part.of_kind('PRTSketch'):
        try:
            f = frame(part, s)
        except ERRORS:
            put('nine numbers', 'not a frame')
            continue
        skew = abs(dot(*(part.value(support(part, s), 'DataBloc')[i:i+3] for i in (0, 3)))) > NEAR
        if skew:
            put('nine numbers', 'v not at right angles to h')
        try:
            r = drawn_on(part, s)
            put('nine numbers against the stored plane of its curves', 'no curve' if r is None else verdict(r, NEAR), residual=r)
        except ERRORS as why:
            put('nine numbers against the stored plane of its curves', 'not read: '+str(why)[:40])
        on, way, role = sort_of(part, s)
        u = support(part, s)
        nat = compare(f, natural(f.o, f.n))
        put('mode', way, f"SupportMode {part.value(u, 'SupportMode')}", 'another origin is named' if part.link(u, 'OriginElts') is not None else '',
            'a direction sense is set' if part.value(u, 'HDirectionSense') or part.value(u, 'VDirectionSense') else '')
        put('its own normal gives h and v', way, role, 'on '+on if on != 'other' else 'on another support',
            ('as the rule' if nat['turn'] < NEAR else 'turned')+', '+('at the foot' if nat['shift'] < CLOSE else 'moved'), residual=nat['turn'])
        try:
            under = beneath(part, s)
            tilt, lift = far(under.n, f.n), abs(dot(sub(f.o, under.p), under.n))
            put('plane and normal from the rows', way, role, 'on '+on, 'normal '+('same' if tilt < NEAR else 'opposite' if far(neg(under.n), f.n) < NEAR else 'other'),
                'in it' if lift < CLOSE else 'not in it', residual=lift if lift < CLOSE else None)
        except ERRORS as why:
            put('plane and normal from the rows', way, role, 'on '+on, 'refused: '+str(why)[:40])
        if on == 'face':
            try:
                held = part.stored_face((listed(part.link(u, 'GenerElts')) or listed(part.link(u, 'SupportElts')))[0])
                r = off(held, Plane(f.o, f.n))
                put('sketch on a face against the stored face', way, role, 'in it' if r < CLOSE else 'not in it', residual=r if r < CLOSE else None)
            except ERRORS+(AttributeError,):
                put('sketch on a face against the stored face', way, role, 'not read')
            try:
                (tree,) = part.faces_of((listed(part.link(u, 'GenerElts')) or listed(part.link(u, 'SupportElts')))[0])
                made = part.made_face(tree)
                put('side of a sketch on a face', part.kind(tree[1]), 'GenerSense', part.sign(u, 'GenerSense'),
                    'out of the material' if far(made.n, f.n) < NEAR else 'into it' if far(made.n, neg(f.n)) < NEAR else 'other')
            except ERRORS:
                pass
    part.inputs = 'stored'
    for s in part.of_kind('GSMPlane', 'GSMLine', 'GSMPoint'):
        d = part.link(s, 'TypeObject')
        kind, rev = part.kind(d), part.value(d, 'Orientation')
        if kind == 'GSMInternal' and part.role(s) not in BASE:
            put('definition', 'none: '+part.kind(s))
            continue
        of, sort = {'GSMPlane': (plane, Plane), 'GSMLine': (_axis, Line), 'GSMPoint': (_point, tuple)}[part.kind(s)]
        on = part.kind(part.link(d, 'RefPlane'))
        what = part.role(s) if kind == 'GSMInternal' else kind+(' from a face' if on in FACE else '')
        try:
            held = part.geometry(s, sort)
        except ERRORS:
            put('definition', what, 'no stored geometry')
            continue
        try:
            part.loose = False
            made = of(part, s)
        except ERRORS as why:
            put('definition', what, 'refused')
            continue
        if sort is tuple:
            r = far(made, held)
            put('definition', what, verdict(r), residual=r)
            continue
        if kind == 'GSMPlaneOffset' and made.u:
            put('stored u, v and origin of an offset plane', 'from a face' if on in FACE else 'from a plane',
                'those of its reference, moved' if max(far(held.u, made.u), far(held.v, made.v)) < NEAR and far(held.p, made.p) < CLOSE else 'others')
        r = off(made, held) if sort is Plane else apart(made, held)
        same = dot(made[1], held[1]) > 0
        put('definition', what, 'the face has no side' if part.loose else '', f'Orientation {rev}' if rev else '', verdict(r),
            '' if r >= CLOSE else 'same sense' if same else 'opposite sense', residual=r)
    part.inputs = 'rows'
    for s in part.of_kind('GSMPlane'):
        try:
            held = part.geometry(s, Plane)
            made = plane(part, s)
            r = off(made, held)
            put('chain from the rows alone', part.kind(part.link(s, 'TypeObject')) if part.role(s) not in BASE else 'reference plane', verdict(r),
                '' if r >= CLOSE else 'same sense' if dot(made.n, held.n) > 0 else 'opposite sense', residual=r)
        except ERRORS:
            continue
    for s in part.of_kind('AxisSystem'):
        try:
            a = axes(part, s)
            put('axis system', 'right-handed' if far(cross(a.h, a.v), a.n) < NEAR else 'not right-handed')
            g = part.geometry(s, list)
            r = max([far(q.p, a.o)*NEAR/CLOSE for q in g]+[far(q.n, x) for q, x in zip(g, (a.n, a.h, a.v))]+[far(q.u, x) for q, x in zip(g, (a.h, a.v, a.n))])
            put('axis system', 'three planes: normals z, x, y, first directions x, y, z', verdict(r, NEAR), residual=r)
        except ERRORS:
            put('axis system', 'not read')
        put('axis system', 'current' if part.value(s, '_Cur') == 1 else 'not current', '')
    for s in part.of_kind('GSMDirection'):
        part.inputs = 'stored'
        try:
            d, g = direction(part, s), part.geometry(s, Line)
            put('direction', 'of a '+part.kind(part.link(s, 'ElementDir')) if part.link(s, 'ElementDir') is not None else 'three numbers', verdict(far(d, g.d), NEAR), residual=far(d, g.d))
        except ERRORS:
            pass
    part.inputs = 'rows'
    for s in part.of_kind('Shaft', 'Groove'):
        try:
            a = turns(part, s)
        except ERRORS:
            put('axis of a Shaft or Groove', 'refused')
            continue
        n, found = part.result_of.get(s), []
        for c in part.past['results'][n]['cells'] if n else ():
            cell = part.past['cells'].get(c, {})
            for t in part.cell_tags.get(c, ()) if cell.get('result') == n and cell.get('key') else ():
                try:
                    found.append(apart(a, part.kernel.cylinder(part.kernel.refs(t)[0])[0]))
                except ERRORS:
                    continue
        put('axis of a Shaft or Groove', 'no cylinder' if not found else 'all its cylinders '+verdict(max(found)), residual=max(found, default=None))
    for s in part.of_kind('Hole'):
        try:
            g, w = frame(part, part.one(s, 'Profile')), hole_section(part, s)
            put('section of a hole', 'h against the normal of the placing sketch times Rev', near_vector(g.h, [('', w.h)]))
            put('section of a hole', 'v is h of the placing sketch', verdict(far(g.v, w.v), NEAR))
            put('section of a hole', 'origin is the point', verdict(far(g.o, w.o)), residual=far(g.o, w.o) if far(g.o, w.o) < CLOSE else None)
        except ERRORS:
            put('section of a hole', 'not read')
    for s in part.of_kind(*names190.PRISM):
        axis_of = part.link(part.link(s, 'Direction'), 'Direction')
        put('direction of a prism', 'the normal of its sketch' if part.kind(axis_of) == 'Profile' else 'another')
        try:
            faces = part.faces(s)
        except Refused:
            continue
        for word, tree in faces.items():
            try:
                made = part.made_face(tree)
                r = off(made, part.kernel.face(part.cell(tree, part.result_of.get(s))))
            except ERRORS+(AttributeError,):
                continue
            put(f'{word[0]} face of a {part.kind(s)}', 'waits for an update' if part.waits(s) else '', verdict(r), residual=r)
        for word, name in (('end', 'EndLimit'), ('start', 'StartLimit')):
            limit = part.link(s, name)
            to = part.link(limit, 'Init')
            if part.limit_types(s)[word == 'start'] != 4 or to is None:
                continue
            part.inputs = 'stored'
            try:
                q = support_plane(part, to)
                held = part.kernel.face(part.cell(getattr(part, word)(s), part.result_of.get(s)))
                gap = part.size(limit, 'OffsetFromSurface') if part.link(limit, 'OffsetFromSurface') is not None else 0.0
                r = off(q, held)
                put('limit up to a '+('plane' if part.kind(to) == 'GSMPlane' else 'face'), 'end lies '+('in it' if r < CLOSE and not gap else 'at the offset' if abs(r-abs(gap)) < CLOSE else 'elsewhere'))
            except ERRORS+(AttributeError,):
                pass
            part.inputs = 'rows'
    for s in part.of_kind('GSMTool', 'PRTSketch', 'AxisSystem', 'GSMPlane', 'GSMPoint', 'GSMLine', 'MechanicalTool', 'HybridBody'):
        if part.role(s) in BASE:
            continue
        owner = part.rows[s][1]['owner']
        root = part.link(owner, 'MainTool') is not None or part.link(owner, '_ReferencePlanes') is not None
        put('owner', part.kind(s), 'MechanicalPart' if root else str(part.kind(owner)), 'in its list' if s in listed(part.link(owner, '_FtrList')) else 'not in its list')
    return out


def _facts(job):
    from tools import corpus187
    key, row = job
    try:
        part = Part.read(corpus187.WORK/row['file'])
        return key, facts(part) if part.kernel else None, part.kernel.form if part.kernel else 'no geometry'
    except ERRORS as why:
        return key, None, type(why).__name__


def measure(processes=2, sample=1, large=False):
    """One save per design. Producers with an odd number and the others apart. large: only designs whose
    specification is above 600,000 bytes. They were not looked at when the rules were found."""
    from tools import corpus187, recipes194
    held = corpus187.parts()
    if large:
        known = {r['design_number'] for r in held.values()}
        fresh = {r['design_number']: (k, r) for k, r in sorted(corpus187.parts(most=12_000_000).items()) if r['design_number'] not in known}
        jobs = sorted(fresh.values(), key=lambda job: job[0])
    else:
        jobs = [(k, held[k]) for k in sorted(recipes194.last_saves(held))]
    halves, forms = (Tally(), Tally()), Counter()
    rows = dict(jobs)
    with Pool(processes) as pool:
        for key, found, form in pool.imap_unordered(_facts, jobs[::sample], chunksize=8):
            forms[form] += 1
            for label, residual in found or ():
                halves[rows[key]['producer'] % 2 == 0].add(label, rows[key], residual)
    both = Tally()
    for half in halves:
        for label, r in half.items():
            row = both.setdefault(label, [0, set(), set(), 0.0])
            row[0], row[3] = row[0]+r[0], max(row[3], r[3])
            row[1].update(r[1])
            row[2].update(r[2])
    return dict(parts=len(jobs[::sample]), geometry=dict(forms), all=both.plain(), odd=halves[0].plain(), even=halves[1].plain())


def record():
    """What may be published: nothing but kinds, and only what three producers have."""
    both = {}
    for name, large in (('survey', False), ('kept apart', True)):
        found = measure(large=large)
        few = [r for r in found['all'].values() if r['producers'] < 3]
        both[name] = dict(parts=found['parts'], geometry=found['geometry'],
                          all={k: v for k, v in found['all'].items() if v['producers'] >= 3},
                          halves={k: [found[h].get(k, {}).get('rows', 0) for h in ('odd', 'even')] for k, v in found['all'].items() if v['producers'] >= 3},
                          left_out=dict(labels=len(few), rows=sum(r['rows'] for r in few)))
    return dict(rows='rows, designs, producers; residual is mm or a difference of unit vectors. halves: rows from producers with an odd and an even number',
                native_runs=0, frames={k: numbers(p) for k, p in BASE.items()}, level=[3.0e-7, LEVEL, 2.4e-4],
                measured=both)


def dump(data):
    return json.dumps(data, indent=1, sort_keys=True)+'\n'


# ---------------------------------------------------------------- shown

def show(part, out=print):
    tell = lambda v: ' '.join(f'{x+0.0:.6g}' for x in v)
    for s in part.of_kind('PRTSketch'):
        try:
            f = frame(part, s)
            out(f'sketch {s} on {", ".join(w for w in sort_of(part, s) if w)}: o {tell(f.o)}  h {tell(f.h)}  v {tell(f.v)}  n {tell(f.n)}')
        except ERRORS as why:
            out(f'sketch {s}: {why}')
    for s in part.of_kind('GSMPlane'):
        try:
            p = plane(part, s)
            out(f'plane {s} {part.kind(part.link(s, "TypeObject")) if part.role(s) not in BASE else part.role(s)}: through {tell(p.p)}  n {tell(p.n)}')
        except ERRORS as why:
            out(f'plane {s}: {why}')
    for s in part.of_kind('AxisSystem'):
        try:
            a = axes(part, s)
            out(f'axis system {s}: o {tell(a.o)}  x {tell(a.h)}  y {tell(a.v)}  z {tell(a.n)}')
        except ERRORS as why:
            out(f'axis system {s}: {why}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('show', 'check'):
        commands.add_parser(name).add_argument('part')
    new = commands.add_parser('sketch')
    new.add_argument('--plane', choices=('xy', 'yz', 'zx'), default='xy')
    new.add_argument('--offset', type=float, default=0.0)
    new.add_argument('--reverse', action='store_true', help='Orientation 1 of the offset plane')
    new.add_argument('--turn', nargs=2, metavar=('AXIS', 'DEGREES'), help='first turned about x, y or z of the part')
    survey = commands.add_parser('measure')
    survey.add_argument('--sample', type=int, default=1)
    survey.add_argument('--large', action='store_true', help='the 30 designs kept apart')
    commands.add_parser('record', help='both surveys into state/h198.json')
    args = parser.parse_args(argv)
    if args.command == 'show':
        show(Part.read(args.part))
    elif args.command == 'check':
        bad = 0
        for s, what, r, remark in judge(Part.read(args.part)):
            wrong = r is not None and r > CLOSE and 'waits' not in remark
            bad += wrong
            print(f'{s:6} {what}: {"not checked" if r is None else "WRONG" if wrong else "waiting" if r > CLOSE else "agrees"}{"  "+remark if remark else ""}')
        print(f'{bad} wrong')
        return int(bad > 0)
    elif args.command == 'sketch':
        p = BASE[args.plane+'-plane']
        if args.turn:
            demand(args.turn[0] in 'xyz', 'an axis is x, y or z')
            p = turned(p, Line((0., 0., 0.), tuple(float(c == args.turn[0]) for c in 'xyz')), float(args.turn[1]))
        p = offset(p, args.offset, args.reverse)
        print(json.dumps(dict(DataBloc=numbers(p), GenerSense=1, SupportMode=4, normal=[0.0+x for x in p.n])))
    elif args.command == 'record':
        RECORD.write_text(dump(record()), encoding='utf8')
    else:
        print(json.dumps(measure(sample=args.sample, large=args.large), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
