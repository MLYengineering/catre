"""H-149: the mark of a pending edit, for any parameter of any feature.

When a dimension is changed and the part is not yet updated, CATIA R21 saves the new value, a new
identifier and time in the header of the parameter, and marks what depends on it: a synchronized
bit is cleared in every reference that leads from the parameter to the part, and a stale bit is set
in every object on that way and in the product node. The solid stays as it was.

`plan` predicts those bits from a part and the parameter alone, with the propagation of H-102.
`observe` reads them from two saves. `apply` writes them, at fixed width. It never starts CATIA.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from struct import error as struct_error, pack
import sys

from catre.foundation import compact
from catre.graph import compact_at, header_id, tables, uint, word
from catre.scope import need
from catre.synchro import INPUT, OUTPUT, STALE, SYNCED, State, flag_at, parts
from catre.sections import section
from tools import k24, profile98

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h149.json'
SCALARS = ('LENGTH', 'ANGLE')
# Field types that hold a reference. 0x0b is the input of a relation.
REFERENCES = (0x17, 0x1a, 0x0b)
OBJECTS = re.compile(rb'\x7c\x04....\x7c\x05', re.S)


class Refused(ValueError):
    pass


def demand(ok, reason):
    if not ok:
        raise Refused(reason)


@dataclass(frozen=True)
class Header:
    """Where a scalar parameter keeps its identifier, the second of its last change and its value."""
    ident: int
    ident_at: int
    clock_at: int
    value_at: int


def objects(spec):
    """The objects of a specification by serial number, and its dictionary.

    One catalog and one object section are required. The kind of field head of an object is not: R21
    writes 14 and 54 where R19 writes 12 and 52, and neither matters for the references read here.
    """
    found = list(tables(spec))
    demand(len(found) == 1, 'catalogs')
    lo, stop, words = found[0]
    starts = [m.start() for m in OBJECTS.finditer(spec[:stop])]
    demand(lo == 0 and len(starts) == 1 and len(set(words)) == len(words), 'object_section')
    rows, _ = section(spec, starts[0], stop, words)
    demand(rows and all(a.serial < b.serial for a, b in zip(rows, rows[1:])), 'serials')
    return {r.serial: r for r in rows}, words


def _product_id(header, words):
    """H-165. ASMPRODUCT may carry a key and a catalogue descriptor after its counters."""
    try:
        return header_id(header, words)
    except ValueError:
        pass
    need(header[0] in (0, 8) and header[1] in (0, 4), 'product flags')
    kind, p = word(header, 2, words)
    _, p = word(header, p, words)
    need(kind == 'ASMPRODUCT' and header[p] == 0xea and header[p+5] == 0x80, 'product stamp')
    ident, p = compact_at(header, p+11)
    for _ in range(2):
        _, p = compact_at(header, p)
    need(header[p] in (0, 1, 2), 'product class')
    p += 1
    if header[0] == 8:
        need(header[p] == 0x82, 'product selector')
        _, p = word(header, p+1, words)
    if header[p] == 0xe5:
        need(header[p+1:p+5] == b'\x2e\0\0\0', 'product descriptor')
        p += 5+46
    need(p+1 == len(header) and 0x81 <= header[p] <= 0xd0, 'product extent')
    return ident


def product_node(product):
    """Where the product stream keeps the stale bit of the part, and the identifier of that node.

    k24.product_node expects the R21 header and one fixed frame. Other releases have neither, but the
    same object section with one ASMPRODUCT object. The identifier is None where its header is not read.
    """
    try:
        row, ident = k24.product_node(product)
        return flag_at(row), ident
    except (ValueError, IndexError, KeyError):
        pass
    try:
        found = list(tables(product))
        if len(found) != 1:
            return None, None
        _, stop, words = found[0]
        starts = [m.start() for m in OBJECTS.finditer(product[:stop])]
        if len(starts) != 1:
            return None, None
        rows, _ = section(product, starts[0], stop, words)
    except (ValueError, IndexError, KeyError):
        return None, None
    nodes = [r for r in rows if r.kind == 'ASMPRODUCT']
    if len(nodes) != 1:
        return None, None
    try:
        head, body, _ = parts(product, nodes[0])
        ident = _product_id(product[head:body-6], words)
    except (ValueError, IndexError, KeyError, struct_error):
        ident = None
    return flag_at(nodes[0]), ident


class Part:
    """The specification of one part as objects, with the place of both streams in the file."""

    def __init__(self, raw):
        self.raw = raw
        streams = {e['type']: e['payload'] for e in profile98.catalog(raw)[0]}
        demand('CATPrtCont' in streams and 'CATProdCont' in streams, 'streams')
        self.spec, self.product = streams['CATPrtCont'], streams['CATProdCont']
        demand(raw.count(self.spec) == 1 and raw.count(self.product) == 1, 'stream_not_unique')
        self.spec_at, self.product_at = raw.find(self.spec), raw.find(self.product)
        self.rows, self.words = objects(self.spec)
        self.state = State(self.spec, self.rows, self.words)
        self.ids = {}
        for i in self.state.fields:
            try:
                self.ids[i] = self.header_ident(i)[0]
            except (ValueError, IndexError):
                continue
        self.by_ident = {}
        self.by_identifier = set()
        self.followed = set()
        for i, ident in self.ids.items():
            self.by_ident.setdefault(ident, []).append(i)
        # The product node carries the stale bit of the part. Where it cannot be read the mark can still
        # be planned, but not written.
        self.product_flag_at, self.product_ident = product_node(self.product)

    @property
    def pending(self):
        return self.product_flag_at is not None and bool(self.product[self.product_flag_at] & STALE)

    def header_ident(self, i):
        """Identifier of an object and where it stands, as catre.graph reads a header, with positions.

        Behind kind and role: EA and four bytes, then a stamp. The stamp is 80, four bytes and a closing
        byte, or FE F6 and sixteen bytes in many public parts. An object whose flag byte has bit 8 holds
        one more number before its identifier.
        """
        row = self.rows[i]
        head, body, _ = parts(self.spec, row)
        p = head+2
        for _ in range(2):
            _, p = word(self.spec, p, self.words)
        need(self.spec[p] == 0xea, 'header')
        p += 5
        if self.spec[p] == 0x80:
            p += 6
        elif self.spec[p:p+2] == b'\xfe\xf6':
            p += 18
        else:
            raise ValueError('stamp')
        if self.spec[head+1] & 8:
            _, p = compact_at(self.spec, p)
        ident, q = compact_at(self.spec, p)
        need(q <= body, 'header')
        return ident, p, q

    def header(self, i):
        row = self.rows[i]
        demand(row.kind in SCALARS, 'not_a_scalar_parameter')
        ident, p, q = self.header_ident(i)
        demand(self.spec[q] == 0x80, 'clock')
        slot = self._scalar(row)
        demand(slot.offset is not None, 'value_not_found')
        return Header(ident, p, q, slot.offset)

    def _scalar(self, row):
        from catre._framed_graph import scalar
        try:
            return scalar(self.spec, row, self.words)
        except (ValueError, IndexError, struct_error) as exc:
            raise Refused('unsupported_scalar') from exc

    def value(self, i):
        row = self.rows[i]
        demand(row.kind in SCALARS, 'not_a_scalar_parameter')
        return self._scalar(row).value

    def unset(self, i):
        """Historical name for a known one-byte real without an editable double.

        H-178 identifies these as numbers. Unknown encodings still fail header().
        """
        row = self.rows[i]
        try:
            return row.kind in SCALARS and self._scalar(row).offset is None
        except Refused:
            return False

    def driver(self, i):
        """The relation that sets this parameter, or None. A driven parameter keeps a filled reference
        named Valby. Changing its number would be undone by the relation at the next update."""
        for f in self.state.fields.get(i, ()):
            if f.name == 'Valby' and not f.empty and f.type in REFERENCES:
                found = self.by_ident.get(f.operand, ())
                return self.rows[found[0]].kind if len(found) == 1 else 'relation'
        return None

    def find(self, kind, role, value=None):
        """The parameters of one kind and role, optionally with one value."""
        return [i for i, row in self.rows.items() if row.kind == kind and row.role == role
                and (value is None or abs(self.value(i)-value) < 1e-9)]

    def target(self, i, field):
        """The objects a reference field leads to.

        By its link where the links of the object can be read. Otherwise by the identifier that the field
        holds: a synchronized reference keeps the identifier it last saw on its target, and an edit gives
        the changed object a new one. That is used for relations, whose links are not read, and for a link
        that leads through an object without the named result. `self.by_identifier` counts the latter.
        """
        links = self.state.links.get(i, {})
        failed = False
        if i not in self.state.opaque and field.name in links:
            try:
                return self.state.targets(links[field.name])
            except ValueError:
                failed = True
        found = self.by_ident.get(field.operand, ())
        if failed:
            self.by_identifier.add((i, field.name))
            return set(found)
        if len(found) == 1 and (i in self.state.opaque or found[0] in self.state.opaque):
            return set(found)
        return set()

    def reach(self, i, field):
        """Where the plan goes from a reference field when asked to follow: its target, and H-170.

        Not the default. The independent check of H-165 does not see these references and cannot
        confirm a mask that includes them.

        A filled reference without a link of its own, such as the imported geometry of a sketch, leads to
        the one other object whose identifier it holds. Without that the marks stop in front of an object
        that uses the changed one. `self.followed` counts these.
        """
        found = self.target(i, field)
        if not found and (i in self.state.opaque or field.name not in self.state.links.get(i, {})):
            other = self.by_ident.get(field.operand, ())
            if len(other) == 1 and other[0] != i:
                self.followed.add((i, field.name))
                return set(other)
        return found


def plan(part, starts, follow=False, never_built=()):
    """Cleared references and stale objects once the objects in `starts` have changed.

    The rule of H-102: an object with a synchronized input that leads to a changed object becomes
    stale and counts as changed, and the outputs of a stale object count as changed.

    never_built: objects that are stale whatever they lead to, with every input open. A feature that
    arrived from another part has seen none of its inputs here (H-177).
    """
    never_built = set(never_built)
    changed, cleared, stale = set(starts) | never_built, {}, set(never_built)
    again = True
    while again:
        again = False
        for i, items in part.state.fields.items():
            for f in items:
                key = i, f.name
                if key in cleared or f.empty or f.type not in REFERENCES or not f.marker & SYNCED \
                        or not f.marker & (INPUT | OUTPUT):
                    continue
                target = part.reach(i, f) if follow else part.target(i, f)
                if f.marker & INPUT:
                    if not target & changed and i not in never_built:
                        continue
                    stale.add(i)
                    changed.add(i)
                elif i in stale:
                    changed |= target
                else:
                    continue
                cleared[key] = f
                again = True
    return cleared, stale


def observe(before, after):
    """What differs between two saves of one part, object by object.

    Returns the references that lost their synchronized bit, the objects that became stale, the objects
    whose content changed otherwise, and anything that fits none of these.
    """
    a, b = Part(before), Part(after)
    demand(list(a.rows) == list(b.rows) and [r.kind for r in a.rows.values()] == [r.kind for r in b.rows.values()],
           'different_objects')
    markers, flags, content, other = set(), set(), [], []
    for i, row in a.rows.items():
        other_row = b.rows[i]
        x = bytearray(a.spec[row.offset:row.end])
        y = bytearray(b.spec[other_row.offset:other_row.end])
        if i in a.state.fields:
            old = {f.name: f for f in a.state.fields[i]}
            new = {f.name: f for f in b.state.fields[i]}
            for name in old.keys() & new.keys():
                f, g = old[name], new[name]
                if f.marker != g.marker:
                    if f.marker & SYNCED and g.marker == f.marker & ~SYNCED:
                        markers.add((i, name))
                    else:
                        other.append([i, row.kind, 'marker', name, f.marker, g.marker])
                x[f.offset-row.offset] = y[g.offset-other_row.offset] = 0
            p, q = flag_at(row)-row.offset, flag_at(other_row)-other_row.offset
            if x[p] != y[q]:
                if y[q] == x[p] | STALE:
                    flags.add(i)
                else:
                    other.append([i, row.kind, 'flag', x[p], y[q]])
            x[p] = y[q] = 0
        if x != y:
            content.append(i)
    return dict(markers=markers, flags=flags, content=content, other=other,
                product_stale=b.pending and not a.pending,
                kinds={i: [a.rows[i].kind, a.rows[i].role] for i in content})


def fresh_identifier(part, width):
    """An identifier that no object and not the product uses, whose stored form has the given width.

    Five bytes hold any identifier. One or two bytes hold a compact one, below 80 or below 5120.
    """
    demand(part.product_ident is not None, 'product_identifier')
    used = set(part.ids.values()) | {part.product_ident, 0, 0xffffffff}
    top = max(n for n in used if n != 0xffffffff)
    if width == 5:
        demand(top < 0xfffffffe, 'identifier_exhausted')
        return top+1
    low, high = {1: (1, 80), 2: (80, 5120)}.get(width, (0, 0))
    for n in (*range(max(low, top+1), high), *range(low, min(high, top+1))):
        if n not in used:
            return n
    raise Refused('no_identifier_of_that_width')


def apply(raw, edits, follow=False):
    """A copy of the part with each parameter set to a new value and marked as pending.

    edits: object number -> value. Only bits and bytes at fixed places change: value, identifier and
    second of each parameter, the bits of `plan`, and the stale bit of the product node.
    """
    part = Part(raw)
    demand(edits, 'no_edit')
    demand(part.product_flag_at is not None, 'product_node')
    demand(not part.pending, 'already_pending')
    headers = {i: part.header(i) for i in edits}
    demand(all(isfinite(value) for value in edits.values()), 'nonfinite_value')
    demand(all(abs(part.value(i)-value) > 1e-9 for i, value in edits.items()), 'same_value')
    cleared, stale = plan(part, set(edits), follow)
    demand(cleared and stale, 'nothing_depends_on_it')
    demand(not any(part.state.stale(i) for i in stale), 'already_stale')
    out = bytearray(raw)
    for i, value in sorted(edits.items()):
        h = headers[i]
        new = fresh_identifier(part, h.clock_at-h.ident_at)
        part.ids[i] = new
        base = part.spec_at
        out[base+h.ident_at:base+h.clock_at] = compact(new) if h.clock_at-h.ident_at < 5 else b'\x80'+pack('<I', new)
        clock = uint(part.spec, h.clock_at+1)+1
        out[base+h.clock_at+1:base+h.clock_at+5] = pack('<I', clock)
        out[base+h.value_at:base+h.value_at+8] = pack('<d', float(value))
    for f in cleared.values():
        out[part.spec_at+f.offset] ^= SYNCED
    for i in stale:
        out[part.spec_at+flag_at(part.rows[i])] |= STALE
    out[part.product_at+part.product_flag_at] |= STALE
    made = bytes(out)
    seen = observe(raw, made)
    demand(seen['markers'] == set(cleared) and seen['flags'] == stale and sorted(seen['content']) == sorted(edits)
           and not seen['other'] and seen['product_stale'] and len(made) == len(raw), 'self_check')
    return made


def compare(built, pending):
    """Test the prediction against two saves that CATIA wrote: one built, one with a pending edit."""
    seen = observe(built, pending)
    part = Part(built)
    cleared, stale = plan(part, set(seen['content']))
    predicted = set(cleared)
    return dict(
        changed=[[i, *seen['kinds'][i]] for i in seen['content']],
        markers=dict(observed=len(seen['markers']), predicted=len(predicted),
                     missing=sorted([i, part.rows[i].kind, n] for i, n in seen['markers']-predicted),
                     extra=sorted([i, part.rows[i].kind, n] for i, n in predicted-seen['markers'])),
        flags=dict(observed=len(seen['flags']), predicted=len(stale),
                   missing=sorted([i, part.rows[i].kind] for i in seen['flags']-stale),
                   extra=sorted([i, part.rows[i].kind] for i in stale-seen['flags'])),
        other=seen['other'], product_stale=seen['product_stale'],
        exact=seen['markers'] == predicted and seen['flags'] == stale and not seen['other'] and seen['product_stale'])


def reproduce(built, pending):
    """Write the mark into the built save and compare with the pending save that CATIA wrote.

    'identical': the specification is CATIA's byte for byte, apart from the identifier and the second of
    each changed parameter, which CATIA chooses. Otherwise the reason why the comparison does not apply.
    """
    seen = observe(built, pending)
    a, b = Part(built), Part(pending)
    scalars = [i for i in seen['content'] if a.rows[i].kind in SCALARS]
    if not scalars or len(scalars) != len(seen['content']):
        return 'not a scalar edit: '+', '.join(sorted({a.rows[i].kind for i in seen['content']}))
    made = Part(apply(built, {i: b.value(i) for i in scalars}))
    if len(made.spec) != len(b.spec):
        return f'identifier of another width ({len(b.spec)-len(made.spec):+d} byte)'
    free = set()
    for i in scalars:
        h = made.header(i)
        free |= set(range(h.ident_at, h.clock_at+5))
    left = sum(x != y for j, (x, y) in enumerate(zip(made.spec, b.spec)) if j not in free)
    return 'identical' if not left else f'{left} bytes differ'


def harvest(folder):
    """The 28 pairs of the second native session, from a local folder. Counts and names only."""
    from tools import harvest130, session2
    folder = Path(folder)
    out = {}
    for specimen in harvest130.SPECIMENS:
        a, b = (folder/session2.saved('h_'+specimen.key, state) for state in ('built', 'pending'))
        if not (a.is_file() and b.is_file()):
            continue
        built, pending = a.read_bytes(), b.read_bytes()
        try:
            row = compare(built, pending)
            row['written_by_us'] = reproduce(built, pending)
        except (Refused, ValueError) as exc:
            row = dict(refused=str(exc))
        out[specimen.key] = dict(family=specimen.family, **row)
    return out


def pending_pairs():
    """name -> (bytes, pair, lengths). The original of each pair of H-144 with its edit written as pending:
    the new value and the mark, and the solid of the original. Each has an identity of its own."""
    from catre.product import Identity
    from tools import split147
    cases = json.loads((ROOT/'state/h144.json').read_text(encoding='ascii'))['cases']
    out = {}
    for name, pair in cases.items():
        number = int(name[1:])
        ref = pair['original']
        raw = split147._build(pair, 'original', Identity(ref['epoch'], 14800+number, line_id=ref['line_id']))
        part = Part(raw)
        old, new = float(pair['access']['from_mm']), float(pair['access']['to_mm'])
        edits = {}
        for serial in pair['length_records']:
            # A record may hold the dimension in another form, such as a radius for a diameter.
            stored = part.value(int(serial))
            edits[int(serial)] = new*stored/old
        out[f'P{number:02}_pending.CATPart'] = (apply(raw, edits), name, edits)
    return out


def summary(folder=None):
    made = pending_pairs()
    rules = json.loads((ROOT/'state/h098_rules.json').read_text(encoding='utf8'))
    rows = {}
    for name, (raw, pair, edits) in made.items():
        seen = Part(raw)
        signature = profile98.signature(raw)
        rows[name] = dict(pair=pair, bytes=len(raw), sha256=sha256(raw).hexdigest(),
                          lengths={str(i): v for i, v in sorted(edits.items())},
                          stale_objects=sum(seen.state.stale(i) for i in seen.state.fields),
                          profile98_violations=len(profile98.violations(rules, signature)),
                          profile98_checked=sum(profile98.checked(rules, signature).values()))
    out = dict(schema='catre.pending/1', hypothesis='H-149', status='candidate', catia_tested=False,
               control=dict(part='A6 of H-129, built by tools.pending131', taken_by_catia_at_a_plain_update=True,
                            reproduced_byte_for_byte=control()),
               pending_pairs=rows)
    if folder is not None:
        found = harvest(folder)
        out['native_harvest'] = dict(
            source='second native session, saves built and pending of each specimen, local',
            specimens=len(found), prediction_exact=sorted(k for k, r in found.items() if r.get('exact')),
            written_identical=sorted(k for k, r in found.items() if r.get('written_by_us') == 'identical'),
            cases=found)
    return out


def control():
    """The generic writer on K5.13 against the part of H-131 that CATIA took at a plain update."""
    from tools import k513, pending131
    source = k513.build()[0]
    radius, = Part(source).find('LENGTH', 'Radius', 15.0)
    return apply(source, {radius: 18.0}) == pending131.build()


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    h = sub.add_parser('harvest', help='test the prediction on the returned native pairs')
    h.add_argument('folder', type=Path)
    c = sub.add_parser('compare', help='test the prediction on two saves')
    c.add_argument('built', type=Path)
    c.add_argument('pending', type=Path)
    r = sub.add_parser('record', help='write state/h149.json. With a folder the native part is measured again')
    r.add_argument('folder', type=Path, nargs='?')
    args = cli.parse_args(argv)
    try:
        if args.command == 'harvest':
            found = harvest(args.folder)
        elif args.command == 'compare':
            found = compare(args.built.read_bytes(), args.pending.read_bytes())
        else:
            found = summary(args.folder)
            if args.folder is None and RECORD.is_file():
                # Without the local saves the recorded native measurement is kept as it is.
                found['native_harvest'] = json.loads(RECORD.read_text(encoding='ascii')).get('native_harvest')
            RECORD.write_text(json.dumps(found, indent=1, allow_nan=False)+'\n', encoding='ascii')
            return 0
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read the file')
    print(json.dumps(found, indent=1, allow_nan=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
