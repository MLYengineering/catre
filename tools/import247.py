"""H-247. A whole CATPart that holds one solid without a feature, as CATIA keeps an imported one.

    python3 -m tools.import247 write OUT --demo box|cylinder|ring|cone|torus-edge
    python3 -m tools.import247 check PART      what every reader here finds. Under `leads` stand rules that native parts leave too
    python3 -m tools.import247 beside PART     a public part of this kind against ours with the same body, stream by stream
    python3 -m tools.import247 natives         what the public parts of this kind hold, needs the index of tools.corpus187

    from tools import body232, import247
    raw = import247.write(body232.Body(points, edges, faces), 'Bracket')

The body has planes, cylinders, cones, tori, spheres and spline patches, edges of any shape, and one closed shell.
tools.body232 and formats/h249.md say how it is given. What does not fit is refused with brep206.Open, a ValueError, before anything is written.

The part has 16 rows: what every part starts with, a geometrical set, and one row `Solid` in the PartBody. No sketch, no
Pad. All 46 public designs of R21 that hold one solid and nothing else have these 16. Order, numbers and marks are those of
the 19 of them whose body is a HybridBody. They come from one producer, see formats/h247.md.

Nothing here was opened in CATIA.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import json
from math import atan2, cos, dist, isfinite, sqrt
from pathlib import Path
import re
import struct
from types import SimpleNamespace
from zlib import crc32

from catre import preview
from catre.archive import LE, SHORT
from catre.cgm_pad import Journal, support
from catre.product import Identity, product
from catre.properties import FIN, REGISTRATION, SYMBOLS, X, blob, string, symbol
from catre.results import layers
from tools import body232, brep206, display232, empty192, judge232, ring232
from tools.brep206 import Open, need

SET, SOLID = 'set', 'solid'
ORDER = ('catalog', 'part', 'body', 'bag', 'properties', 'volume', 'area', 'mass', 'xy', 'xy.inner', 'yz', 'yz.inner', 'zx', 'zx.inner', SET, SOLID)
# Where the identifiers of the rows lie above that of the bag, and when a row opened and closed, as events behind the closing of
# the catalogue manager. The same in all 19 designs, but that in one the second half came a second later.
IDENTS = dict(zip(ORDER, (None, 23, 21, 0, 22, None, None, None, 10, 9, 12, 11, 14, 13, 18, 20)))
EVENTS = dict(zip(ORDER, ((None, 0), (5, 52), (7, 50), (16, 15), (18, 51), (19, None), (20, None), (21, None), (24, 36), (26, 35), (28, 38),
                          (30, 37), (32, 40), (34, 39), (46, 47), (49, 48))))
PLACES = 8                         # of the catalogue: what a part needs without a sketch and a feature
KEYS = (2, 8, 14, 20)              # of the four results in the history: three planes and the solid
FIRST = SHORT(5)+LE(1)+LE(15)+SHORT(1)+SHORT(4)+LE(14)+LE(1)+SHORT(1)+b'0'       # the attribute that every history begins its list with
LAST = SHORT(1)+LE(1)+LE(0)
LARGEST = 1e6                      # mm from the origin. Two public solids reach 122 m. The display has 24 bits, so 0.06 mm is left there
NAME = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9 _.+-]{0,58}[A-Za-z0-9_+-])?')
ERRORS = (ValueError, LookupError, struct.error, StopIteration, TypeError, AttributeError, ZeroDivisionError, RuntimeError)


# ---------------------------------------------------------------- the rows

def rows(name, solid, identity):
    """The specification as rows of tools.empty192. The template has all of them but this `Solid`."""
    t = empty192.template()
    made = {label: json.loads(json.dumps(t['rows'][label])) for label in ORDER if label != SOLID}
    # A solid that no feature made: no switch, no link, and its name stands in its own row and in the body.
    made[SOLID] = dict(lead=0, first=0, flag=0, kind='Solid', role=solid, serial='$s:solid', stamp='$t:solid', ident='$i:solid', changed='$c:solid',
                       made='$m:solid', mark=3, fields=[dict(name='MMAlias', seen=1, marker=192, type=18, tag='')], closing='$u:solid',
                       link=dict(head=20, owner='$s:body', links=[]), display=[['FromArtToShape', 2, 1]], type='Solid')
    part, body = made['part'], made['body']
    entry = lambda label: dict(to='$s:'+label, seen='$i:'+label)
    empty192.links_of(part)['_FtrList']['entries'] = [entry(x) for x in ('xy', 'yz', 'zx', 'body', 'properties', SET)]
    empty192.links_of(body)['_FtrList'] = held = dict(place=0, entries=[entry(SOLID)])
    body['link']['links'] = [['_FtrList', held]]
    part['link']['links'] = [[n, '$s:set' if n == 'CurrentFeature' else to] for n, to in part['link']['links']]
    now = identity.epoch+identity.elapsed
    for f in part['fields']:
        f['seen'] = {'_FtrList': '$i:properties', 'CurrentFeature': 3}.get(f['name'], f['seen'])
    part['fields'].insert(1, dict(name='ShowNoShowStamp', seen=4, marker=192, type=28, tag='', value=now))
    body['fields'] = [dict(name='_FtrList', seen='$i:solid', marker=244, type=26, tag=''), dict(name='MMAlias', seen=969, marker=192, type=18, tag='', value=solid)]
    made['bag']['fields'] = []
    made[SET]['display'] = [['VPGlobal', '84c4ff00']]
    place = {n: i for i, n in enumerate(('fixed', 'Type', 'NO_MODIFY', 'TypeObject', 'Activity', 'Position', 'NewActivity', 'FromExternalSpecification'))}
    for label in ('xy', 'yz', 'zx'):
        made[label]['display'].insert(0, list(ring232.HIDDEN))
        made[label]['fields'].sort(key=lambda f: place.get(f['name'], len(place)))
    first, base = identity.clock, 20000
    values = {'$name': name, '$g': [0, 73], '$v:catalogLinks': [[1, 0], [3, 0], [7, 0]]}
    for i, label in enumerate(ORDER):
        opened, closed = EVENTS[label]
        values.update({'$s:'+label: i+1, '$i:'+label: base+(IDENTS[label] or 0), '$c:'+label: identity.epoch, '$m:'+label: identity.epoch,
                       '$t:'+label: [first+(opened or 0), 0], '$u:'+label: [first+(closed or 0), 0]})
    values.update({'$c:part': now, '$t:catalog': identity.uid(0x52).hex()})
    out, slots = [empty192.fill(made[label], values) for label in ORDER], t['slots']['empty']
    types, place = [], {}
    for o in out:                           # the types in the order of first use, each with the place of its catalogue
        kind = o.pop('type')
        if kind and kind not in place:
            types.append([slots[empty192.CATALOG_OF[kind]], t['types'][kind]])
            place[kind] = len(types)
        o['tag'] = place[kind] if kind else empty192.NONE
        if kind:
            o['link']['tag'] = place[kind]
    return dict(form=t['form'], built=t['built'], level=t['level'], more='', types=types, count=len(out), rows=out)


# ---------------------------------------------------------------- the solid and what leads to it

def geometry(written, identity):
    """CGMGeom: three planes, then the records of the body. Returns the stream and the tags that history and display need."""
    j = Journal()
    for name, zero in (('xy', 0xee), ('yz', 0xdd), ('zx', 0xf3)):
        support(j, name, zero)
    last = j.items[-1].tag
    made = written.after(last)
    stamp = identity.epoch+identity.elapsed
    cgm = ring232.envelope(j.encode()+made.records, len(j.items)+made.count, last+made.count, [made.group], stamp, replace(identity, epoch=stamp).uid(0x100))
    return cgm, dict(j.ids), made


def history(serial, tags, made, second):
    """CATMFBRP: one result for each plane and one for the solid, which was made from nothing. Each face has the number of its
    place in the shell as its name. The head is 0, as in all native parts whose single solid stands in a HybridBody."""
    out, cells = [], []
    results = [(serial[x], tags[x+'body'], [(tags[x+'face'], None)]+[(tags[f'{x}e{i}'], LE(i+2)) for i in range(4)], False) for x in ('xy', 'yz', 'zx')]
    results.append((serial[SOLID], made.group, [(t, None) for t in made.faces], True))
    for n, (key, (of, group, held, shown)) in enumerate(zip(KEYS, results), 1):
        own = range(key+1, key+1+len(held))
        for k, (cell, (tag, _)) in enumerate(zip(own, held)):
            # Edges of a plane count from 2. Its face has no name.
            said = str(k+1).encode() if shown or k else b''
            label = (LE(1)+said if not shown else LE(len(said))+said) if said else b''
            row = LE(key)+SHORT(0)+b'\0'+SHORT(len(label))+label+SHORT(0)+bytes([shown])+SHORT(0)+SHORT(1)+SHORT(4)+LE(tag)+b'\0'
            cells.append(SHORT(3)+LE(cell)+LE(len(row))+row)
        row = b'\0'+struct.pack('<IIHIB', second, 10000*n, 4, of, shown)+LE(len(own))+b''.join(map(LE, own))
        row += SHORT(0)+SHORT(1)+SHORT(4)+LE(group)+SHORT(0)+LE(0)
        out.append(SHORT(2)+LE(key)+LE(len(row))+row)
    return SHORT(13)+b'\1'+LE(0)+LE(len(out))+b''.join(out)+LE(len(cells))+b''.join(cells)+LE(0)+LE(1) + \
        FIRST+LAST


def modes(serial, ident):
    """CATBRepModeContainer: who is current, the body with its solid, every row that can be shown. No sketch."""
    s = serial
    parts, listed = [s['part'], s['body'], s[SET]], [s['xy'], s['yz'], s['zx'], -1, -1, s[SOLID], -1]
    heads = [[2, 2, 0, s[SET]], parts, [-1, s[SOLID], -1], [-1]*3, [-1]*3, [ident.get(x, -1) for x in parts+listed], listed, [-1]*5+[s['body']]*2]
    return b''.join(struct.pack(f'<I{len(v)}i', len(v), *v) for v in heads)+LE(7)+bytes(28)


def comments():
    """CATStdCont as imported parts have it: the two layers hold a comment besides. Public parts made in CATIA leave it out."""
    data, more = layers(alternate=True), b'\1'+blob(b'Comment')+LE(1)+bytes([0, 18])+LE(1)+blob(b'NoComment')
    for name in (b'General', b'Basic geometry'):
        head = b'\1'+blob(b'Name')+LE(1)+bytes([0, 18])+LE(1)+blob(name)
        start = data.index(head)
        row = data.rindex(b'CATStdLayersAndFilters.CATLayer', 0, start)+len(b'CATStdLayersAndFilters.CATLayer')
        need(data[row:row+4] == LE(2) and data.count(head) == 1, 'layers')
        data = data[:row]+LE(3)+data[row+4:start+len(head)]+more+data[start+len(head):]
    return data


def catalogue(name, doc):
    """CATDocumentProperty: a place for the catalogue of every type, and how often it is used. Two for each row."""
    used = Counter(doc['types'][o['tag']-1][0] for o in doc['rows'] if o['tag'] != empty192.NONE)
    counts = [2, 1, 1, None, 6, None, 1, None]
    places = [(symbol(0, b'CATPart', name.encode('ascii')), 0)]
    places += [(symbol(i, b'feat', (family+'.feat').encode()), 2*used[i] if n is None else n) for i, ((family, _), n) in enumerate(zip(SYMBOLS, counts), 1)]
    need(set(used) <= {i for i, n in enumerate(counts, 1) if n is None}, 'a type without a place')
    data = REGISTRATION+string(b'CATDocumentProperty')+X('800100000000220200000022')+LE(len(places)-1)
    for i, (raw, n) in enumerate(places):
        data += (b'\0'+string(b'CATSymbolProperty') if not i else b'')+X('e002000000002202000000')
        data += (b'\0'+string(b'CATOctetArray') if not i else b'')+X('e0030000000022')+LE(len(raw))
        data += b''.join(b';\1'+bytes([u]) for u in raw)+X('9f2200000000220000000023')+LE(n)+b'!'+SHORT(int(i == 5))+b'!\0\0\x9f'
    return data+b''.join(b'$'+LE(i) for i in range(1, len(places)))+FIN


# ---------------------------------------------------------------- display and picture

def strips(f):
    """A stored face with its triangles in strips. Public faces with more than a few triangles have them so, and
    catpart-parser passes over flat ones that do not. Each strip starts at the first triangle left and goes the longest way."""
    left, ranks = {}, f['ranks']
    for i in range(0, len(ranks), 3):
        a, b, c = ranks[i:i+3]
        left.update({(a, b): c, (b, c): a, (c, a): b})
    runs, row, single = [], [], []

    def walk(a, b):
        out, used = [a, b], set()
        while True:
            edge = (out[-2], out[-1]) if len(out) % 2 == 0 else (out[-1], out[-2])
            c = left.get(edge)
            if c is None or frozenset((*edge, c)) in used:
                return out
            out.append(c)
            used.add(frozenset((*edge, c)))
    for i in range(0, len(ranks), 3):
        a, b, c = ranks[i:i+3]
        if left.get((a, b)) != c:
            continue
        best = max((walk(*e) for e in ((a, b), (b, c), (c, a))), key=len)
        for k in range(len(best)-2):
            x, y, z = best[k:k+3] if k % 2 == 0 else (best[k+1], best[k], best[k+2])
            for e in ((x, y), (y, z), (z, x)):
                left.pop(e, None)
        if len(best) > 3:
            runs.append((2, len(best)))
            row += best
        else:
            single += best
    how = {bit: n for bit, n in ((1, len(single)//3), (2, len(runs))) if n}
    return dict(f, kind=0x40 | sum(how) | f['kind'] & 8, how=how, runs=runs, ranks=single+row)


def turned(mesh, body):
    """Does a triangle face into the material? So it comes where the body is smaller than what 24 bits tell apart at its place."""
    for f, (s, _) in zip(mesh.faces, body.faces):
        for t in f.triangles:
            a, b, c = (p for p, _ in t)
            n, far = brep206.cross(brep206.add(b, a, -1), brep206.add(c, a, -1)), max(dist(a, b), dist(b, c), dist(c, a))
            up = s.axis if s.kind == 'plane' else tuple(sum(v[k] for _, v in t) for k in range(3))
            if brep206.dot(n, n) > (.001*far)**2 and brep206.dot(n, up) <= 0:
                return True
    return False


def sag(body):
    """How far a chord may lie from its arc. 0.1 mm, as the display states, and less where that would spoil a face.

    A tube thinner than that turns round, and a flat face between a short arc and its chord keeps no triangle."""
    out = [display232.SAG]+[s.minor/4 for s, _ in body.faces if s.kind == 'torus']+[s.radius/4 for s, _ in body.faces if s.kind == 'sphere']
    for s, loops in body.faces:
        for loop in loops if s.kind == 'plane' else ():
            arcs = [body.edges[e] for e, _ in loop if isinstance(body.edges[e].arc, body232.Arc)]
            if len(loop) == 2 and arcs:
                out.append(.9*max(e.arc.radius*(1-cos(body232.sweep(body, e)/4)) for e in arcs))
    return max(min(out), 1e-5)


def meshed(body):
    """The mesh, with finer chords where 0.1 mm spoils a face: a triangle beside a curved rim falls over, two points become one in
    the 24 bits of the display, or a narrow face does not part. Coarser ones on a surface that would ask for too many."""
    steps, why, made = [1, 3, 9, 27], None, None
    free = any(s.kind in ('sphere', 'patch') for s, _ in body.faces) or any(e.arc and not isinstance(e.arc, body232.Arc) for e in body.edges.values())
    while steps:
        k = steps.pop(0)
        try:
            mesh = display232.mesh(body, sag(body)/k)
        except Open as stop:
            why = why or stop
            if 'too many triangles' in str(stop):
                steps = [k/4] if .02 < k <= 1 else []
            continue
        sides = Counter((a[0], b[0]) for f in mesh.faces for t in f.triangles for a, b in zip(t, (*t[1:], t[0])))
        if not turned(mesh, body) and (not free or max(sides.values(), default=0) == 1):
            made = mesh
            break
        made = made or mesh
    if made is None:
        raise why
    return made._replace(sag=display232.SAG)


def display(mesh, made, path, identity):
    """CATCGRCont. The mesh hangs on the row of the solid, and its faces, edges and corners carry the tags of the body."""
    stamp = identity.epoch+identity.elapsed
    streams = display232.write([(mesh, made, path)])
    (_, a, b), = display232.spans(streams['scene'])
    old = streams['scene'][a:b]
    need(streams['scene'][a-4:a] == LE(len(old)+4), 'length of the mesh')
    block = display232.decode_block(old)
    new = display232.encode_block(dict(block, faces=[strips(f) for f in block['faces']]))
    scene = streams['scene'][:a-4]+LE(len(new)+4)+new+streams['scene'][b:]
    streams['scene'] = scene[:2]+LE(len(scene)-2)+scene[6:]
    return display232.container(streams, replace(identity, epoch=stamp), (stamp+11644473600)*10_000_000)


def picture(mesh):
    """CATPreview: the mesh from above at an angle, each triangle in the shade of its direction."""
    w, h = preview.WIDTH, preview.HEIGHT
    right, up = (-.5**.5, .5**.5, 0.), (-6**-.5, -6**-.5, 2*6**-.5)
    flat = [[tuple(brep206.dot(p, v) for v in (right, up, (1., 1., 1.))) for p, _ in t] for f in mesh.faces for t in f.triangles]
    lo, hi = ([f(p[k] for t in flat for p in t) for k in (0, 1)] for f in (min, max))
    scale = min(.86*w/max(hi[0]-lo[0], 1e-9), .8*h/max(hi[1]-lo[1], 1e-9))
    near, pixels = [-float('inf')]*(w*h), [preview.BACKGROUND]*(w*h)
    for t in flat:
        a, b, c = ((w/2+scale*(x-(lo[0]+hi[0])/2), h/2-scale*(y-(lo[1]+hi[1])/2), z) for x, y, z in t)
        size = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if size >= -1e-9:                   # seen from behind, or from the side
            continue
        n = brep206.cross(*(tuple(p-q for p, q in zip(v, a)) for v in (b, c)))
        shade = .55+.45*abs(n[2])/sqrt(brep206.dot(n, n)) if n[2] else .55
        light = .25*(n[0] < 0)*abs(n[0])/sqrt(brep206.dot(n, n))
        colour = tuple(round(v*min(1., shade+light)) for v in preview.TOP)
        for y in range(max(0, int(min(a[1], b[1], c[1]))), min(h, int(max(a[1], b[1], c[1]))+1)):
            for x in range(max(0, int(min(a[0], b[0], c[0]))), min(w, int(max(a[0], b[0], c[0]))+1)):
                u, v = ((x+.5-a[0])*(c[1]-a[1])-(y+.5-a[1])*(c[0]-a[0]))/size, ((b[0]-a[0])*(y+.5-a[1])-(b[1]-a[1])*(x+.5-a[0]))/size
                deep = a[2]+u*(b[2]-a[2])+v*(c[2]-a[2])
                if u >= 0 and v >= 0 and u+v <= 1 and deep > near[y*w+x]:
                    near[y*w+x], pixels[y*w+x] = deep, colour
    return bytes(4)+preview.jpeg(pixels, w, h)


# ---------------------------------------------------------------- the file

def own(written, name):
    """An identity for each body and name, so that the same call gives the same bytes and two bodies are two documents."""
    return Identity(1600000000, crc32(name.encode()+written.records), elapsed=1)


def parts(body, name, identity, solid):
    """Every stream by its name."""
    for what, text in (('name', name), ('name of the solid', solid)):
        need(isinstance(text, str) and NAME.fullmatch(text), f'the {what} has to be 1 to 60 plain letters, digits, spaces or _ . + -')
    try:
        body = body232.Body(*body)
        for p in body.points.values():
            need(all(type(x) in (int, float) and isfinite(x) and abs(x) <= LARGEST for x in p), f'a corner is no point within {LARGEST:g} mm of the origin')
        written = body232.write(body)
        mesh = meshed(body)
    except Open:
        raise
    except (TypeError, AttributeError, LookupError, ValueError, OverflowError, ZeroDivisionError) as why:
        raise Open(f'the body is not given as tools.body232 asks: {type(why).__name__} {why}') from None
    got, bare = display232.volume(mesh)
    need(not bare and got > 0 and not turned(mesh, body), 'the body is too fine for the numbers of the display at this place')
    identity = identity or own(written, name+' '+solid)
    doc = rows(name, solid, identity)
    serial, ident = {label: n for n, label in enumerate(ORDER, 1)}, {o['serial']: o['ident'] for o in doc['rows']}
    cgm, tags, made = geometry(written, identity)
    return dict(CATPrtCont=empty192.write(doc), CATProdCont=ring232.named(product(identity, product_id=ident[serial['part']]+1), name), CGMGeom=cgm,
                CATMFBRP=history(serial, tags, made, identity.epoch), CATBRepModeContainer=modes(serial, ident), CATSeeBodyCont=LE(1)+LE(made.group)+bytes(16),
                CATStdCont=comments(), CATCGRCont=display(mesh, made, (serial['part'], serial['body'], serial[SOLID]), identity),
                CATDocumentProperty=catalogue(name+'.CATPart', doc), CATPreview=picture(mesh)), identity


def write(body, name='Part1', *, identity=None, solid='Solid1'):
    """A whole CATPart with the body as one solid without features. Raises `Open` with the reason, and then nothing is written.

    `solid` is the name that the tree shows. Native parts have there what the other program called it. `Solid` alone is
    the name of the results of features, and readers take the row for one of these."""
    need(solid != 'Solid', 'the solid needs another name than Solid, which the results of features carry')
    return ring232.document(*parts(body, name, identity, solid))


# ---------------------------------------------------------------- bodies to try it with

def prism(outlines, low, high):
    """A body between two heights. Each outline: [(x, y, None or (x, y of a centre, against the clock))], the edge from a corner
    to the next. The outer one runs against the clock, holes with it, so that the material lies on the left."""
    points, edges, faces = {}, {}, []
    for k, row in enumerate(outlines):
        n = len(row)
        for i, (x, y, arc) in enumerate(row):
            for z, end in ((low, 'low'), (high, 'high')):
                points[k, i, end] = (float(x), float(y), float(z))
                bow = arc and body232.Arc((float(arc[0]), float(arc[1]), float(z)), (0., 0., 1. if arc[2] else -1.), sqrt((x-arc[0])**2+(y-arc[1])**2))
                edges[k, i, end, 'edge'] = body232.Edge((k, i, end), (k, (i+1) % n, end), bow)
            edges[k, i, 'up'] = body232.Edge((k, i, 'low'), (k, i, 'high'), None)
        for i, (x, y, arc) in enumerate(row):
            j = (i+1) % n
            loop = [((k, i, 'low', 'edge'), True), ((k, j, 'up'), True), ((k, i, 'high', 'edge'), False), ((k, i, 'up'), False)]
            side = body232.cylinder((float(arc[0]), float(arc[1]), float(low)), (0., 0., 1.), edges[k, i, 'low', 'edge'].arc.radius, arc[2]) if arc else \
                body232.plane(points[k, i, 'low'], (float(row[j][1]-y), float(x-row[j][0]), 0.))
            faces.append((side, [loop]))
    for z, end, way in ((low, 'low', -1.), (high, 'high', 1.)):
        loops = [[((k, i, end, 'edge'), way > 0) for i in range(len(row))][::1 if way > 0 else -1] for k, row in enumerate(outlines)]
        faces.append((body232.plane((0., 0., float(z)), (0., 0., way)), loops))
    return body232.Body(points, edges, faces)


def circle(x, y, r, hole=False):
    return [(x+r, y, (x, y, not hole)), (x-r, y, (x, y, not hole))]


def box(w, d, h):
    return prism([[(0, 0, None), (w, 0, None), (w, d, None), (0, d, None)]], 0, h)


def frustum(below, above, h):
    """A cone without its tip, in two halves."""
    body = prism([circle(0, 0, below)], 0, h)
    points = {name: (x*above/below, y*above/below, z) if name[2] == 'high' else (x, y, z) for name, (x, y, z) in body.points.items()}
    edges = {name: e._replace(arc=e.arc._replace(radius=float(above))) if e.arc and name[2] == 'high' else e for name, e in body.edges.items()}
    wall = body232.cone((0., 0., 0.), (0., 0., 1.), float(below), atan2(above-below, h), True)
    return body232.Body(points, edges, [(wall, loops) if s.kind == 'cylinder' else (s, loops) for s, loops in body.faces])


def rounded(w, d, h, big, small):
    """A block whose upright edges are rounded with `big` and the edges around its top with `small`. Where both meet lies a piece of a torus."""
    need(0 < small < big < min(w, d)/2 and small < h, 'radii of a rounded block')
    x, y, level = w/2-big, d/2-big, h-small
    ways = [(0, -1), (1, 0), (0, 1), (-1, 0)]                  # outward at the sides, against the clock
    middles = [(x, -y), (x, y), (-x, y), (-x, -y)]             # of the corner between a side and the next
    points, edges, faces = {}, {}, []
    at = lambda m, n, r, z: (m[0]+r*n[0], m[1]+r*n[1], z)
    for i in range(4):
        # Side i runs from station 2i-1 to 2i, the corner behind it from 2i to 2i+1.
        for s, n in ((2*i, ways[i]), (2*i+1, ways[(i+1) % 4])):
            for name, r, z in (('foot', big, 0.), ('rim', big, level), ('top', big-small, h)):
                points[name, s] = at(middles[i], n, r, float(z))
            edges['up', s] = body232.Edge(('foot', s), ('rim', s), None)
            edges['bow', s] = body232.Edge(('rim', s), ('top', s), body232.Arc(at(middles[i], n, big-small, level), (float(n[1]), float(-n[0]), 0.), float(small)))
    for i in range(4):
        for a, b, arc in (((2*i-1) % 8, 2*i, False), (2*i, 2*i+1, True)):
            for name, r, z in (('foot', big, 0.), ('rim', big, level), ('top', big-small, h)):
                edges[name, 'edge', a] = body232.Edge((name, a), (name, b), body232.Arc((*map(float, middles[i]), float(z)), (0., 0., 1.), float(r)) if arc else None)
            n = ways[i]
            low = body232.cylinder((*map(float, middles[i]), 0.), (0., 0., 1.), float(big), True) if arc else body232.plane(points['foot', a], (*map(float, n), 0.))
            over = body232.torus((*map(float, middles[i]), float(level)), (0., 0., 1.), float(big-small), float(small), True) if arc else \
                body232.cylinder(at(middles[i], n, big-small, float(level)), (float(-n[1]), float(n[0]), 0.), float(small), True)
            faces.append((low, [[(('foot', 'edge', a), True), (('up', b), True), (('rim', 'edge', a), False), (('up', a), False)]]))
            faces.append((over, [[(('rim', 'edge', a), True), (('bow', b), True), (('top', 'edge', a), False), (('bow', a), False)]]))
    faces.append((body232.plane((0., 0., 0.), (0., 0., -1.)), [[(('foot', 'edge', s), False) for s in range(7, -1, -1)]]))
    faces.append((body232.plane((0., 0., float(h)), (0., 0., 1.)), [[(('top', 'edge', s), True) for s in range(8)]]))
    return body232.Body(points, edges, faces)


DEMOS = {'box': lambda: box(40, 30, 20), 'cylinder': lambda: prism([circle(0, 0, 20)], 0, 30), 'ring': lambda: ring232.ring(20, 12, 30),
         'cone': lambda: frustum(20, 10, 30), 'torus-edge': lambda: rounded(60, 40, 20, 10, 3)}


# ---------------------------------------------------------------- what a file says

def solids(doc):
    """(rows that are a solid without a feature, the kinds that no such part has)."""
    kind, found = {o['serial']: o['kind'] for o in doc['rows']}, []
    for o in doc['rows']:
        if o['kind'] == 'Solid' and kind.get(o['link'].get('owner')) in empty192.BODIES:
            found.append(o)
    plain = {'CATCatalogManager', 'MechanicalPart', *empty192.BODIES, 'GSMTool', 'DefaultValuesBag', 'MechanicalPartProperties', 'VOLUME', 'AREA', 'MASS',
             'GSMPlane', 'GSMInternal', 'Solid'}
    return found, sorted(set(kind.values())-plain)


def cells(blob, key):
    """[(name, number of attributes)] of the cells of one result of the history. R21 writes version 13."""
    from tools.built226 import results
    of, _, _, _, made_from, spots = results(blob)
    two, out = lambda p: int.from_bytes(blob[p:p+2], 'little'), []
    on, _ = ring232.attributes(blob)
    for n in next(v['nodes'] for all_ in of.values() for v in all_ if v['key'] == key):
        p = spots['sources', n]+4*len(made_from[n][1])+1
        label = blob[p+2:p+2+two(p)]
        whole = len(label) > 4 and int.from_bytes(label[:4], 'little') == len(label)-4
        out.append((label[4:].decode('latin1') if whole else label.hex(), len(on[n])))
    return out


def faces_of(book, group):
    """The faces of a group in the order of its shells."""
    down = lambda tag: brep206.refs(book[tag])[0]
    return [f for v in down(group) for r in down(v) for s in down(r) for f in down(s)]


def structure(held, doc, part):
    """What the streams of a part with one such solid and nothing else say against the 46 of R21 that CATIA wrote."""
    from tools import built226
    found, more = solids(doc)
    if len(found) != 1 or more:
        return [f'{len(found)} solids without a feature, and rows of the kinds {", ".join(more) or "every part has"}']
    o, by, bad = found[0], {x['serial']: x for x in doc['rows']}, []
    s, body = o['serial'], by[o['link']['owner']]
    whole, lists = next(x for x in doc['rows'] if x['kind'] == 'MechanicalPart'), lambda x: [e['to'] for e in empty192.links_of(x)['_FtrList']['entries'] if e]
    value = lambda x, name: next((f.get('value') for f in x['fields'] if f['name'] == name), None)
    bad += ['the body does not list its solid alone']*(lists(body) != [s])
    bad += ['body and solid have two names']*(value(body, 'MMAlias') != o['role'])
    bad += ['the part does not list planes, body, properties and set']*(
        sorted(by[x]['kind'] for x in lists(whole)) != sorted(['GSMPlane']*3+[body['kind'], 'GSMTool', 'MechanicalPartProperties']))
    bad += ['the current object is no geometrical set']*(by[empty192.single(whole, 'CurrentFeature')]['kind'] != 'GSMTool')
    turn = [(x['ident'], x['changed'], ring232.at_once(x['closing'])) for x in doc['rows'] if x['ident'] and isinstance(x.get('closing'), list)]
    bad += ['a row waits for an update']*any(x['flag'] & 4 for x in doc['rows'] if x['ident'] and x['kind'] != 'DefaultValuesBag')
    bad += ['a plane is shown']*any(list(ring232.HIDDEN) not in x['display'] for x in doc['rows'] if x['kind'] == 'GSMPlane')
    bad += ['the solid has no mark for its display']*(['FromArtToShape', 2, 1] not in o['display'])
    bad += ['the layers have no comments']*(b'NoComment' not in held['CATStdCont'].split(b'_VAL')[-1])
    counts = [n for _, n in built226.places(held['CATDocumentProperty']).values()][1:PLACES+1]
    bad += [f'use counts of the catalogue: {counts}']*(counts[:1] not in ([2], [3]) or counts[1:] != [1, 1, 12, 6, 6, 1, 12])
    bad += ['the first attribute of the history has another text']*(held['CATMFBRP'].count(FIRST) != 1)
    bad += ['the history ends otherwise']*(not held['CATMFBRP'].endswith(LAST))
    results = part.history.get(s, [])
    if len(results) != 1 or len(part.results) != 4:
        return bad+['the history has other results than three planes and the solid']
    label = {**empty192.base_labels(doc['rows']), s: 'solid'}
    bad += [f'the {what} is not what rows, tags and times give' for what, same in zip(('history', 'list of modes'), _rebuilt(held, doc, label)) if same is False]
    late = sorted(t for t in turn if t[1] == o['changed'])
    bad += ['rows did not close in the order of their identifiers']*([t[2] for t in late] != sorted(t[2] for t in late))
    bad += ['two rows have one identifier']*(len({t[0] for t in turn}) != len(turn))
    r, head = results[0], part.head
    bad += ['the solid was made from something']*bool(r['inputs'] or any(part.made_from[n][1] for n in r['nodes']))
    bad += ['the solid is not shown']*(not r['shown'])
    bad += ['the head of the history is '+('a result, and the body a HybridBody' if head else '0, and the body a MechanicalTool')]*(
        bool(head) == (body['kind'] == 'HybridBody') or head not in (0, r['key']))
    names = [n for n, _ in cells(held['CATMFBRP'], r['key'])]
    bad += ['the faces are not called 1, 2, 3 and on']*(names != [str(i+1) for i in range(len(names))])
    bad += ['the history lists the faces in another order than the shell']*([part.cells[n][0] for n in r['nodes']] != faces_of(part.solids_book, r['body']))
    bad += ['the solid and its result are of two seconds']*(r['second'] != o['changed'])
    heads, tables = part.modes
    want = [(2, 2, 0, empty192.single(whole, 'CurrentFeature')), None, None, None, None, None, None, (-1,)*5+(body['serial'],)*2]
    planes = [x['serial'] for x in doc['rows'] if x['kind'] == 'GSMPlane']
    want[6] = (*planes, -1, -1, s, -1)
    bad += ['the modes name other rows']*(any(a is not None and a != b for a, b in zip(want, heads)) or any(tables) or
                                          dict(zip(heads[1], heads[2])).get(body['serial']) != s or sorted(heads[2])[-2:] != [-1, s])
    shown = struct.unpack('<6I', held['CATSeeBodyCont']) if len(held['CATSeeBodyCont']) == 24 else None
    return bad+['CATSeeBodyCont does not show the body of the solid alone']*(shown != (1, r['body'], 0, 0, 0, 0))


def check(raw):
    """{reader: [findings]} for a part with one solid without features. Empty lists: nothing found. Under `leads` stand rules that
    native parts leave as well. A stream that no reader gets through is a finding and not an error."""
    from catre.check_document import read_regions
    from tools import built226, combine196, recipes194, seen187, shown234, table188
    out = {}
    try:
        held = {k: v[0] for k, v in built226.streams(raw).items() if v}
        doc, part = empty192.read(held['CATPrtCont']), built226.Part(built226.streams(raw))
        book = brep206.walk(held['CGMGeom'])
        part.solids_book = book.records
        found = solids(doc)[0]
    except ERRORS as why:
        return dict(file=[f'not read: {type(why).__name__} {why}'])
    leads = []

    def ask(name, work, leads_=False):
        try:
            got = work()
            if leads_:
                got, more = got
                leads.extend(more)
            out[name] = [str(x) for x in got]
        except ERRORS as why:
            out[name] = [f'not read: {type(why).__name__} {why}']

    def built():
        for stream, why in part.unread.items():
            yield f'{stream} is not read: {why}'
        for o in found:
            missing, unknown = part.judge(o['serial'], o['serial'])
            yield from (f'{stream}: {why}' for stream, why in (*missing.items(), *unknown.items()) if why)
        yield from part.between()
        yield from part.habits()

    def mesh(h):
        streams = display232.unpacked(held['CATCGRCont'])
        views, shut = display232.read(streams)
        yield from (f'not read: {why}' for _, why in shut)
        need(len(views) == 1, f'{len(views)} meshes')
        yield from display232.check(views[0], h, part.history[found[0]['serial']][0]['body'])
        yield from display232.balls(streams['scene'])
        if views[0].path != (2, found[0]['link']['owner'], found[0]['serial']):
            yield 'the mesh hangs on another row than that of the solid'

    def solid(h):
        yield from brep206.check(h, book)
        got = h.integrate()
        if got['volume'] <= 0:
            yield 'no volume'
        own_ = brep206.solid(book, h.solid.tag)
        if len(own_.shells) != 1:
            yield f'{len(own_.shells)} shells'

    def skin(h):
        m = shown234.mesh(raw)
        if not m['closed'] or m['pieces'] != 1:
            yield 'the displayed mesh is not closed'

    def program():
        from catre import studio
        plan, notes = studio.read(raw)
        yield from notes
        if [op['kind'] for op in plan['operations']] != ['solid']:
            yield 'the program reads something else than one solid'
        elif not plan['operations'][0]['name'].startswith(found[0]['role']):
            yield 'the program reads another name'
        studio.solid(raw)
    # Strict, and not for files with more streams than ours: 12 of the 46 native ones end it.
    ask('regions', lambda: [] if read_regions(raw) else ['no streams'])
    ask('structure', lambda: structure(held, doc, part))
    ask('built226', lambda: list(built()))
    leads += [f'built226: {k}' for k in part.leads()]
    try:
        h = brep206.shown(raw)[1]
    except ERRORS as why:
        out['brep206'] = [f'not read: {why}']
    else:
        ask('brep206', lambda: list(solid(h)))
        ask('display232', lambda: list(mesh(h)))
        ask('shown234', lambda: list(skin(h)))
        ask('frame', lambda: body232.frame(held['CGMGeom'], book)+body232.boxes(book, h))
    ask('judge232', lambda: (lambda own_: (own_.bad, own_.leads))(judge232.judge(held['CGMGeom'])), True)
    ask('file', lambda: judge232.frame(raw))
    ask('links', lambda: ring232.links(raw))
    ask('modes', lambda: ring232.paired(held['CATBRepModeContainer'], doc))
    ask('history', lambda: ring232.ages(held['CATMFBRP'], doc))
    ask('catalogue', lambda: ring232.catalogued(held['CATDocumentProperty'], held['CATProdCont']), True)
    ask('preview', lambda: ring232.pictured(held['CATPreview']))
    ask('recipes194', lambda: [x for *_, found_ in recipes194.check(raw) for x in found_])
    ask('table188', lambda: table188.judge(held['CATPrtCont'], table188.recorded()['table'])[0])
    ask('seen187', lambda: [f"{o['kind']} {o['serial']} {name}" for o, name, number, idents, _ in seen187.inputs(seen187.read(held['CATPrtCont']))
                            if seen187.verdict(number, idents) in ('later', 'earlier')])
    ask('combine196', lambda: combine196.check_part(raw))
    ask('studio', lambda: list(program()))
    return dict(out, leads=leads)


# ---------------------------------------------------------------- against public parts

def tree(doc):
    """{row: what it holds}. Serials and identifiers become names of rows. Times, unique names and the names a user gave go."""
    label = empty192.base_labels(doc['rows'])
    label.update({o['serial']: 'solid' for o in doc['rows'] if o['kind'] == 'Solid'})
    ident = {o['ident']: label.get(o['serial'], '?') for o in doc['rows'] if o['ident']}
    to = lambda x: label.get(x, '?') if isinstance(x, int) else [to(x[0]), x[1]] if isinstance(x, list) else x
    seen = lambda n: '@'+ident[n] if n in ident and n > 9 else n
    out = {}
    for o in doc['rows']:
        links = {n: [(to(e['to']), seen(e['seen'])) for e in t['entries'] if e] if isinstance(t, dict) and 'entries' in t else to(t) for n, t in o['link']['links']}
        fields = {f['name']: {**f, 'seen': seen(f['seen']), **({'value': 'free'} if f['name'] in ('MMAlias', 'ShowNoShowStamp') and f.get('value') else {})} for f in o['fields']}
        kind = doc['types'][o['tag']-1] if 0 < o['tag'] <= len(doc['types']) else None
        value = {k: v for k, v in o.get('parameter', {}).items()}
        out[label.get(o['serial'], '? '+o['kind'])] = dict({k: o.get(k) for k in ('lead', 'first', 'flag', 'kind', 'extra', 'mark')}, serial=o['serial'], type=kind,
            order=[f['name'] for f in o['fields']], fields=fields, links=links, value=value, head=o['link']['head'],
            owner=to(o['link'].get('owner', 0)), display={d[0]: d[1:] for d in o['display']})
    turn = sorted((o['ident'], o['serial']) for o in doc['rows'] if o['ident'])
    low = turn[0][0]
    return dict(out, identifiers=[(label.get(s, '?'), n-low) for n, s in turn])


def beside(raw):
    """What a public part with one solid and nothing else holds that ours with the same body does not, stream by stream.

    {stream: [(place, in the public one, in ours)]}."""
    from tools import built226, profile98
    theirs = {k: v[0] for k, v in built226.streams(raw).items() if v}
    doc = empty192.read(theirs['CATPrtCont'])
    found, more = solids(doc)
    need(len(found) == 1 and not more, 'not one solid alone')
    mine_raw = write(body232.neutral(brep206.shown(raw)[1]))
    mine = {k: v[0] for k, v in built226.streams(mine_raw).items() if v}
    out = dict(CATPrtCont=list(ring232.unlike(tree(doc), tree(empty192.read(mine['CATPrtCont'])))))

    def past(h, d):
        of, held, marks, head, made_from, _ = built226.results(h['CATMFBRP'])
        row, book = {o['serial']: o for o in d['rows']}, brep206.walk(h['CGMGeom']).records
        _, text = ring232.attributes(h['CATMFBRP'])
        every = sorted((v['key'], s, v) for s, all_ in of.items() for v in all_)
        last = every[-1][2]
        return dict(version=h['CATMFBRP'][0], head=head, results=[(k, row[s]['role'] if row[s]['kind'] != 'Solid' else 'solid', v['shown'], v['inputs'], v['nodes'],
                    'of its row' if v['second'] == row[s]['changed'] else 'older') for k, s, v in every], names=[cells(h['CATMFBRP'], k) for k, _, _ in every[:-1]],
                    solid=[n for n, _ in cells(h['CATMFBRP'], last['key'])], attributes=sum(n for _, n in cells(h['CATMFBRP'], last['key'])), marks=sorted(marks.items()),
                    rows=len(text or ()), order=[held[n][0] for n in last['nodes']] == faces_of(book, last['body']))

    def body(h):
        r = list(brep206.walk(h['CGMGeom']).records.values())
        return dict(planes=[(x.kind, x.tag, x.flags, x.data) for x in r[:99]], classes={f'{k:02X}': n for k, n in sorted(Counter(x.kind for x in r).items())},
                    tags_left_out=r[-1].tag-len(r), group='first' if r[99].kind == brep206.BODY else 'behind what lies below it', volume=[x.data[-6:] for x in r if x.kind == brep206.SOLID])

    def seen(h):
        streams = display232.unpacked(h['CATCGRCont'])
        v = display232.read(streams)[0][0]
        return dict(path=[('part', 'body', 'solid')[i] for i in range(len(v.path))], codes=sorted(f.code for f in v.mesh.faces), sag=round(v.mesh.sag, 4),
                    sides=sorted(v.tags.sides), colour=display232.decode_block(v.block)['looks'][0].hex())

    def listed(h):
        return [(a, b, n) for (a, b), (_, n) in zip(empty192.catalogues(h['CATDocumentProperty']).values(), built226.places(h['CATDocumentProperty']).values())]
    shape = lambda h, d: (lambda label: [[label.get(x, x) for x in v] for i, v in enumerate(built226.vectors(h['CATBRepModeContainer'])[0]) if i != 5])(
        {**empty192.base_labels(d['rows']), **{o['serial']: 'solid' for o in d['rows'] if o['kind'] == 'Solid'}})
    ours = empty192.read(mine['CATPrtCont'])
    for name, work in (('CATMFBRP', lambda h, d: past(h, d)), ('CATBRepModeContainer', shape), ('CGMGeom', lambda h, d: body(h)), ('CATCGRCont', lambda h, d: seen(h)),
                       ('CATDocumentProperty', lambda h, d: listed(h))):
        try:
            out[name] = list(ring232.unlike(work(theirs, doc), work(mine, ours)))
        except ERRORS as why:
            out[name] = [('not read', f'{type(why).__name__} {why}', None)]
    for name in ('CATStdCont', 'CATProdCont', 'CATSeeBodyCont', 'GesToler', 'Indexe', 'Data'):
        same = theirs[name] == mine[name] if name in ('CATStdCont', 'GesToler', 'Indexe') else len(theirs[name]) == len(mine[name])
        out[name] = [] if same else [('bytes', len(theirs[name]), len(mine[name]))]
    layout = lambda data: Counter((re.sub(r'^(Cont_)?\.?[0-9a-f]+(_[0-9a-f]+)*$', 'container', n), k) for n, k, *_ in profile98.entries(data))
    a, b = layout(raw), layout(mine_raw)
    out['entries'] = [(k, a[k], b[k]) for k in sorted({*a, *b}) if a[k] != b[k]]
    size = lambda data: [len(d) for n, k, d, *_ in profile98.entries(data) if n == 'CATPropertySets']
    out['CATPropertySets'] = [] if size(raw) == size(mine_raw) else [('bytes', size(raw), size(mine_raw))]
    return out


def _rebuilt(held, doc, label):
    """(Are its history and its modes those that `history` and `modes` write for its serials, tags and times), apart from the
    head and the millionths of a second. None for a history with attributes, and for modes with a MechanicalTool."""
    from tools import built226
    blob, serial, ident = held['CATMFBRP'], {n: s for s, n in label.items()}, {o['serial']: o['ident'] for o in doc['rows']}
    of, cells_, *_ = built226.results(blob)
    last, tags, out = of[serial['solid']][0], {}, [None, None]
    for x in ('xy', 'yz', 'zx'):
        v = of[serial[x]][0]
        tags.update({x+'body': v['body'], x+'face': cells_[v['nodes'][0]][0], **{f'{x}e{i}': cells_[n][0] for i, n in enumerate(v['nodes'][1:])}})

    def bare(b):
        b = bytearray(b)
        b[3:7] = bytes(4)
        p = 11
        for _ in KEYS:
            b[p+11:p+19] = bytes(8)
            p += 10+struct.unpack_from('<I', b, p+6)[0]
        return bytes(b)
    if not any(n for k in KEYS for _, n in cells(blob, k)):
        out[0] = bare(blob) == bare(history(serial, tags, SimpleNamespace(group=last['body'], faces=[cells_[n][0] for n in last['nodes']]), 0))
    if [o['kind'] for o in doc['rows']][2] == 'HybridBody':
        out[1] = held['CATBRepModeContainer'] == modes(serial, ident)
    return out


def _one(key):
    """{rule: what this public part says to it}, or None where it is not one solid and nothing else."""
    from tools import built226, corpus187, profile98
    try:
        spec = corpus187.spec(key)
        if spec.count(b'Solid') == 0:
            return key, None
        doc = empty192.read(spec)
        found, more = solids(doc)
        if len(found) != 1 or more:
            return key, None
    except ERRORS:
        return key, None
    o, by, out = found[0], {x['serial']: x for x in doc['rows']}, {}
    raw = (corpus187.WORK/corpus187._index()['parts'][key]['file']).read_bytes()
    held = {k: v[0] for k, v in built226.streams(raw).items() if v}
    body, whole = by[o['link']['owner']], next(x for x in doc['rows'] if x['kind'] == 'MechanicalPart')
    alias = next((f.get('value') for f in body['fields'] if f['name'] == 'MMAlias'), None)
    out['rows'] = len(doc['rows'])
    out['body'] = body['kind']
    out['order of the rows'] = 'set behind the planes' if doc['rows'][14]['kind'] == 'GSMTool' else 'set in front of the body'
    out['current object'] = by[empty192.single(whole, 'CurrentFeature')]['kind']
    out['planes'] = 'hidden' if all(list(ring232.HIDDEN) in x['display'] for x in doc['rows'] if x['kind'] == 'GSMPlane') else 'shown'
    out['name'] = 'body and solid have one name' if alias == o['role'] else 'two names'
    out['fields of the solid'] = ', '.join(f['name'] for f in o['fields'])
    out['colour of the solid'] = 'there' if any(d[0] == 'VPMesh' for d in o['display']) else 'not there'
    of, cells_, _, head, made_from, _ = built226.results(held['CATMFBRP'])
    every = sorted((v['key'], s, v) for s, all_ in of.items() for v in all_)
    key_, _, last = every[-1]
    out['results'] = ', '.join(f"{k} {by[s]['kind']}" for k, s, _ in every)
    out['head of the history, by body'] = f"{body['kind']}: "+('0' if not head else 'the solid' if head == key_ else 'another')
    out['the solid was made from'] = 'nothing' if not last['inputs'] and not any(made_from[n][1] for n in last['nodes']) else 'something'
    _, text = ring232.attributes(held['CATMFBRP'])
    version = held['CATMFBRP'][0]
    out['attribute with the serial of the solid'] = 'not there' if len(text or ()) < 2 else 'serial of the solid' if set(text.values())-{None} == {str(o['serial'])} else 'other'
    if version >= 13:
        out['names of faces'] = '1, 2, 3 and on' if [n for n, _ in cells(held['CATMFBRP'], key_)] == [str(i+1) for i in range(len(last['nodes']))] else 'other'
        some = [n for _, n in cells(held['CATMFBRP'], key_)]
        out['faces with an attribute'] = 'none' if not any(some) else 'all' if all(some) else 'some'
    out['time of the result'] = 'of its row' if last['second'] == o['changed'] else 'another'
    heads, tables = built226.vectors(held['CATBRepModeContainer'])
    label = {**empty192.base_labels(doc['rows']), o['serial']: 'solid'}
    out['modes'] = ' | '.join(' '.join(str(label.get(x, x)) for x in heads[i]) for i in (1, 2, 6, 7))+(' | no sketch' if not any(tables) else ' | more')
    if version == 13:
        for what, same in zip(('history', 'modes'), _rebuilt(held, doc, label)):
            if same is not None:
                out[f'{what}, written by our rule'] = 'the same bytes' if same else 'others'
    lists = built226.lists(held['CATSeeBodyCont'])
    out['CATSeeBodyCont'] = 'the body of the solid' if [list(x) for x in lists] == [[last['body']], [], [], [], []] else 'other'
    base = lambda v: [v[i][1] for i in range(1, 9)] if len(v) > 8 else None
    out['places of the catalogue'] = len(built226.places(held['CATDocumentProperty']))-1
    out['use counts of the first eight'] = str(base(built226.places(held['CATDocumentProperty'])))
    out['comments in the layers'] = 'there' if b'Comment' in held['CATStdCont'].split(b'_VAL')[-1] else 'not there'
    out['CATStdCont'] = 'as ours' if held['CATStdCont'] == comments() else 'other'
    out['streams besides'] = ', '.join(sorted(set(held)-{'CATBRepModeContainer', 'CATCGRCont', 'CATDocumentProperty', 'CATMFBRP', 'CATPreview', 'CATProdCont', 'CATPrtCont',
                                                        'CATSeeBodyCont', 'CATStdCont', 'CGMGeom', 'Data', 'GesToler', 'Indexe'})) or 'none'
    told = rb'(?i)\.(stp|step|igs|iges|sldprt|prt|x_t|sat|ipt|3dxml)\b'
    out['word of a file it came from'] = 'there' if any(re.search(told, d) for d in held.values()) or \
        any(re.search(told, d) for n, k, d, *_ in profile98.entries(raw) if k == 2 and n == 'CATPropertySets') else 'not there'
    words = held['CATProdCont']
    out['product with revision, source, definition'] = 'there' if b'_Revision' in words and b'_Source' in words and b'_Definition' in words else 'not there'
    try:
        book = brep206.walk(held['CGMGeom'])
    except Open:
        return key, out                         # the records of R20 and before have another form
    r, group = list(book.records.values()), book.records[last['body']]
    out['faces in the history'] = 'as in the shell' if [cells_[n][0] for n in last['nodes']] == faces_of(book.records, last['body']) else 'another order'
    out['group of the solid'] = ('first' if group.tag == r[99].tag else 'behind all below it')+f', ends in {group.data[-2:].hex()}'
    out['groups on the solid'] = sum(x.kind == brep206.BODY for x in r)-3
    out['the head of the solid stream shows'] = 'this group' if list(brep206.visible(book)) == brep206.refs(group)[0] else 'other'
    views, shut = display232.read(display232.unpacked(held['CATCGRCont']))
    out['mesh hangs on'] = ' > '.join(by[s]['kind'] for s in views[0].path) if len(views) == 1 and not shut else 'not read'
    if views:
        out['distance of the mesh, mm'] = round(views[0].mesh.sag, 3)
    try:
        h = brep206.shown(raw)[1]
        ties = Counter((book.records[brep206.in_space(book, e)[0]].kind) for e in h.solid.edges.values())
        out['most edges tie their curves by a record of class'] = f'{ties.most_common(1)[0][0]:02X}'
    except Open:
        pass
    return key, out


def natives():
    """{releases: {rule: {what it says: [designs, producers]}}} of the public parts that hold one solid and nothing else, one save of each design."""
    from multiprocessing import Pool
    from tools import corpus187
    index = corpus187._index()
    held = corpus187.parts(most=300_000, releases=['R19', 'R20', 'R21'])
    before, of, out = {a for a, _ in index['pairs']}, {}, {}
    with Pool(2) as pool:
        got = {k: f for k, f in pool.imap_unordered(_one, sorted(held), chunksize=16) if f}
    for key in sorted(got):
        kept = of.get(held[key]['design_number'])
        if kept is None or kept in before and key not in before:
            of[held[key]['design_number']] = key
    table = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, set()])))
    for design, key in of.items():
        for rule, said in {'designs': 'all', **got[key]}.items():
            row = table['R21' if held[key]['release'] == 'R21' else 'R19 and R20'][rule][str(said)]
            row[0] += 1
            row[1].add(held[key]['producer'])
    for releases in sorted(table, reverse=True):
        out[releases] = {rule: {said: [n, len(who)] for said, (n, who) in sorted(rows_.items(), key=lambda x: -x[1][0])} for rule, rows_ in table[releases].items()}
    return out


def _again(row):
    """One public part: every solid it shows taken as plain data, written as an import and compared."""
    from tools import corpus187
    out = []
    try:
        raw = (corpus187.WORK/row['file']).read_bytes()
        cgm, _, past = brep206.extents(raw)
        book = brep206.walk(cgm)
        tags = brep206.current(book, past)
    except ERRORS:
        return row['design_number'], row['producer'], None
    for tag in tags[:3]:
        try:
            h = brep206.shape(book, brep206.solid(book, tag))
        except ERRORS as why:
            out.append(('not read', str(why), None))
            continue
        try:
            raw = write(body232.neutral(h))
        except Open as why:
            out.append(('refused', str(why), None))
            continue
        found = {k: v for k, v in check(raw).items() if v}
        off = body232.same(h, brep206.shown(raw)[1])
        out.append(('written', found, dict(off, faces=len(h.surfaces))))
    return row['design_number'], row['producer'], out


def sample(every=1, first=0, most=200_000):
    """Solids of public parts, features or not, written as an import: how many come out, how far off, and why the others do not."""
    from multiprocessing import Pool
    rows_ = [r for r in body232.last() if r['bytes'] <= most and r['release'] == 'R21'][first::every]
    with Pool(2) as pool:
        got = pool.map(_again, rows_, chunksize=2)
    plain = lambda why: re.sub(r"[('\d][\d.e+,' )-]*", '# ', str(why)).strip()
    count, why, found, off, who, leads = Counter(), Counter(), Counter(), defaultdict(float), set(), Counter()
    for _, producer, solids_ in got:
        for state, said, size in solids_ or ():
            count[state] += 1
            if state == 'written':
                who.add(producer)
                count['faces'] += size.pop('faces')
                count['without a finding'] += not set(said)-{'leads'}
                count['equal'] += size['volume'] < 1e-7 and size['area'] < 1e-7 and size['centroid_mm'] < 1e-5
                off.update({k: max(off[k], v) for k, v in size.items()})
                leads.update({plain(x) for x in said.pop('leads', ())})
                found.update({f'{k}: {plain(x)}' for k, v in said.items() for x in v})
            else:
                why[f'{state}: {plain(said)}'] += 1
    return dict(designs=len(got), designs_with_a_solid_stream=sum(x[2] is not None for x in got), producers_written=len(who), solids=dict(count),
                off_by_at_most=dict(off), findings=dict(found.most_common()), leads=dict(leads.most_common()), why_not=dict(why.most_common()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    w = sub.add_parser('write', help='a part with one of the built-in bodies')
    w.add_argument('out', type=Path)
    w.add_argument('--demo', choices=DEMOS, default='box')
    sub.add_parser('check', help='what each reader finds').add_argument('part', type=Path)
    sub.add_parser('beside', help='what a public part of this kind holds and ours does not').add_argument('part', type=Path)
    sub.add_parser('natives', help='what the public parts of this kind hold, half a minute')
    sub.add_parser('sample', help='solids of public parts written as imports').add_argument('--every', type=int, default=1, help='only each n-th design')
    sub.choices['sample'].add_argument('--first', type=int, default=0, help='the design to begin with. All take three minutes')
    args = parser.parse_args(argv)
    try:
        if args.command == 'write':
            body = DEMOS[args.demo]()
            raw = write(body, args.out.stem)
            with args.out.open('xb') as f:
                f.write(raw)
            size = brep206.shown(raw)[1].integrate()
            print(json.dumps(dict(bytes=len(raw), volume_mm3=size['volume'], area_mm2=size['area'], catia_tested=False)))
        elif args.command == 'check':
            found = check(args.part.read_bytes())
            print(json.dumps(dict(found, catia_tested=False), indent=1))
            return int(any(v for k, v in found.items() if k != 'leads'))
        elif args.command == 'beside':
            for stream, rows_ in beside(args.part.read_bytes()).items():
                print(stream, 'the same' if not rows_ else '')
                for x in rows_:
                    print('   ', *x, sep='  ')
        else:
            print(json.dumps(natives() if args.command == 'natives' else sample(args.every, args.first), indent=1))
    except (Open, FileExistsError) as why:
        print(f'refused: {why}')
        return 2


if __name__ == '__main__':
    from tools.import247 import main as run
    raise SystemExit(run())
