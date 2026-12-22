"""K24. Change one Pad length in a native R21 part and mark the rest for Update.

Works on your own up-to-date V5R21 part. Solids, history and display stay at the
old length until CATIA runs Update. CATIA has not opened
such a file yet. Read docs/K24-TEST.md first and use a copy.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from struct import pack
import time

from catre.archive import Entry, pack as archive
from catre.check_document import read_regions
from catre.construct import integer
from catre.foundation import compact
from catre.graph import compact_at, header_id, tables, uint, word
from catre.scope import need
from catre.sections import end_of, section
from catre.spec_stream import HEADER, parse
from catre.synchro import STALE, SYNCED, State, flag_at, next_identifier, ordinary, parts
from tools.mixed55 import Experiment, UNSUPPORTED

PRODUCT, SPEC = 12, 16
FEATURES = ('Pad', 'Pocket', 'Hole')
RELEASE = b'V5R21SP0HF0'


@dataclass(frozen=True)
class Pad:
    serial: int
    name: str
    limit: int
    length: int
    mm: float


def headers(e):
    ids = {}
    for i, row in e.rows.items():
        if ordinary(e.s, row) and row.kind!='CATCatalogManager':
            head, body, _ = parts(e.s, row)
            ids[i] = header_id(e.s[head:body-6], e.w)
    return ids


def product_node(data):
    """The ASMPRODUCT record of region 12 and its identifier."""
    (_, stop, words), = tables(data)
    start = len(HEADER)+4
    need(data.startswith(HEADER) and uint(data, start-4)==stop, 'product header')
    _, first = compact_at(data, end_of(data, start, stop, 12))
    rows, _ = section(data, first, stop, words)
    row, = [r for r in rows if r.kind=='ASMPRODUCT']
    head, body, _ = parts(data, row)
    return row, header_id(data[head:body-6], words)


def assemble(regions, edits):
    """Repack the container with the original names and times."""
    entries = [Entry(r.name, r.parent, edits.get(i, r.payload) if r.kind==2 else None, r.marker)
               for i, r in regions.items()]
    return archive(entries, regions[2].name, 0, region_stamps={i: r.times for i, r in regions.items()})


class Part:
    """Read an eligible document. Raise ValueError with the first unsupported property."""

    def __init__(self, raw):
        found = sorted(set(re.findall(rb'V5R\d+SP\d+HF\d+', raw)))
        need(raw.startswith(b'V5_CFV2') and found, 'not a CATIA V5 document')
        need(RELEASE in found, 'saved by '+found[-1].decode()+', only V5R21SP0HF0 is supported')
        self.raw, self.regions = raw, read_regions(raw)
        self.e = e = Experiment(raw)
        self.state = State(e.s, e.rows, e.w)
        kinds = {s.kind for s in e.chain}
        need(kinds<=set(FEATURES), 'unsupported operation '+', '.join(sorted(kinds-set(FEATURES))))
        bodies = e.group('MechanicalTool')
        need(bodies=={3} and set(self.state.fields)>={2, 3, 5}, 'one PartBody required')
        self.ids = headers(e)
        self.product, self.product_id = product_node(self.regions[PRODUCT].payload)

    def owned(self, owner, name, kind):
        i = self.state.links[owner].get(name)
        need(isinstance(i, int) and self.e.rows[i].kind==kind and self.e.owners[i]==owner, 'Pad '+name)
        return i

    def pads(self):
        found = []
        for step in self.e.chain:
            if step.kind=='Pad':
                limit = self.owned(step.operation, 'EndLimit', 'Limit')
                length = self.owned(limit, 'Length', 'LENGTH')
                need(self.e.nodes[length] is not None and self.e.nodes[length].role=='Length', 'Pad length')
                found.append(Pad(step.operation, self.e.nodes[step.operation].alias, limit, length,
                                 self.e.nodes[length].value))
        return found

    def pad(self, name=None):
        pads = [p for p in self.pads() if name in (None, p.name)]
        need(len(pads)==1, 'name exactly one Pad: '+', '.join(p.name for p in self.pads()))
        return pads[0]

    def check_limit(self, pad):
        """Only a plain dimension without a formula can drive the Pad."""
        e = self.e
        row = e.rows[e.fields(pad.limit)['Type']]
        need(row.kind=='PrismLimitType' and e.s[row.end-3:row.end]==b'\x81\x81\x49', 'Pad limit is not a dimension')
        need(not e.rows[pad.length].data, 'length has a relation')
        n = e.nodes[pad.length]
        need(n.payload is not None and e.s[n.payload-1]==0xe6, 'length encoding')

    def check_supports(self):
        """Accept a reference plane, or the section sketch of a Hole without any support."""
        e = self.e
        for i in e.group('SketchSupport'):
            target = self.state.links[i].get('GenerElts')
            section = target is None and e.rows[e.owners[e.owners[i]]].kind=='Hole'
            need(section or isinstance(target, int) and e.rows[target].kind=='GSMPlane',
                 'sketch on a model face')

    def plan(self, pad):
        """Predict the stale state from the synchronization graph."""
        need(not any(self.state.stale(i) for s in self.e.chain for i in (s.operation, 3)),
             'part is not up to date, run Update in CATIA first')
        self.check_limit(pad)
        self.check_supports()
        cleared, stale, changed = self.state.spread(pad.length)
        order = [s.operation for s in self.e.chain]
        need(set(order[order.index(pad.serial):])<=stale and {2, 3, 5, pad.limit}<=stale, 'incomplete spread')
        need(not any(self.state.stale(i) for i in stale), 'an affected object is already stale')
        touched = {self.ids.get(i) for i in changed}-{None, 0}
        for i in self.state.opaque:
            need(not any(f.reference and f.marker & SYNCED and f.operand in touched
                         for f in self.state.fields[i]), 'unread link at '+str(i))
        return cleared, stale


def revise(part, pad, mm, epoch):
    """New payloads of the two regions. Only the length identifier may change its width."""
    cleared, stale = part.plan(pad)
    e = part.e
    data = bytearray(e.s)
    for f in cleared.values():
        need(data[f.offset]==f.marker, 'marker')
        data[f.offset] &= ~SYNCED
    for i in stale:
        data[flag_at(e.rows[i])] |= STALE

    row, node = e.rows[pad.length], e.nodes[pad.length]
    head, body, _ = parts(e.s, row)
    need(node.payload>body, 'length position')
    data[node.payload:node.payload+8] = pack('<d', mm)
    p = head+2
    for _ in range(2):
        _, p = word(e.s, p, e.w)
    p += 11
    old, q = compact_at(e.s, p)
    new = next_identifier([v for v in part.ids.values() if v], part.product_id)
    # Keep the long form of the generated examples. Native files are always compact.
    code = integer(new) if e.s[p]==0x80 else compact(new)
    need(e.s[head+1]==0 and old==node.ident and e.s[q]==0x80 and uint(e.s, q+1)<=epoch, 'length header')
    data[p:q+5] = code+integer(epoch)
    grow = len(code)-(q-p)
    if grow:
        # The record, its header, the object section and the directory offset all count bytes.
        stream = parse(e.s)
        for at in (row.offset+2, row.offset+9, stream.first+2, stream.start+len(HEADER)):
            data[at:at+4] = pack('<I', uint(e.s, at)+grow)
    product = bytearray(part.regions[PRODUCT].payload)
    at = flag_at(part.product)
    need(product[at]==0, 'product flag')
    product[at] |= STALE
    return {PRODUCT: bytes(product), SPEC: bytes(data)}, cleared, stale


def edit(raw, mm, *, epoch, name=None):
    need(type(mm) in (int, float) and isfinite(mm) and .01<=mm<=10000, 'length outside 0.01 to 10000 mm')
    part = Part(raw)
    need(assemble(part.regions, {})==raw, 'container does not reassemble')
    pad = part.pad(name)
    need(mm!=pad.mm, 'length is unchanged')
    edits, cleared, stale = revise(part, pad, float(mm), epoch)
    data = assemble(part.regions, edits)
    return data, verify(raw, data, pad, mm, cleared, stale)


def verify(raw, data, pad, mm, cleared, stale):
    """Read the result again. Everything outside the planned records must be untouched."""
    a, b = Part(raw), Part(data)
    need(a.regions.keys()==b.regions.keys() and
         [i for i in a.regions if a.regions[i].payload!=b.regions[i].payload]==[PRODUCT, SPEC], 'changed region')
    need([p for p in b.pads() if p.serial==pad.serial][0].mm==mm, 'new length')
    chains = [[(s.operation, s.prior, s.result, s.sketch) for s in x.e.chain] for x in (a, b)]
    need(chains[0]==chains[1], 'chain changed')
    x, y = parse(a.e.s), parse(b.e.s)
    touched = {i for i in a.e.rows if a.e.s[a.e.rows[i].offset:a.e.rows[i].end]!=
               b.e.s[b.e.rows[i].offset:b.e.rows[i].end]}
    need(touched==stale | {pad.length} and a.e.s[a.e.rows[1].link:]==b.e.s[b.e.rows[1].link:]
         and x.words==y.words, 'changed record')
    need(all(b.state.stale(i)==(i in stale or a.state.stale(i)) for i in b.state.fields), 'stale objects')
    need(all(b.state.stale(i)==(b.state.role(i)=='open') for i in b.state.fields
             if b.state.role(i)!='none'), 'flag rule')
    need(b.ids[pad.length]==max(b.ids.values()), 'length identifier')
    return dict(pad=pad.name, old_mm=pad.mm, new_mm=mm, bytes=[len(raw), len(data)],
                cleared_markers=len(cleared), stale_objects=len(stale),
                stale_features=[b.e.nodes[s.operation].alias for s in b.e.chain if s.operation in stale],
                sha256=sha256(data).hexdigest(), catia_tested=False)


def inspect(part, pad):
    try:
        cleared, stale = part.plan(pad)
    except UNSUPPORTED as exc:
        return dict(name=pad.name, mm=pad.mm, editable=False, reason=str(exc))
    names = [part.e.nodes[s.operation].alias for s in part.e.chain if s.operation in stale]
    return dict(name=pad.name, mm=pad.mm, editable=True, will_need_update=names)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('source', type=Path, help='your own up-to-date V5R21 CATPart')
    cli.add_argument('output', type=Path, nargs='?', help='new file, never overwritten')
    cli.add_argument('--pad-length', type=float, metavar='MM')
    cli.add_argument('--pad', metavar='NAME', help='required with more than one Pad')
    args = cli.parse_args()
    if (args.output is None)!=(args.pad_length is None):
        cli.error('give both an output file and --pad-length, or neither to inspect the part')
    try:
        raw = args.source.read_bytes()
        if args.output is None:
            part = Part(raw)
            report = dict(pads=[inspect(part, p) for p in part.pads()])
        else:
            if args.output.suffix.lower()!='.catpart':
                cli.error('output filename must end in .CATPart')
            data, report = edit(raw, args.pad_length, epoch=int(time.time()), name=args.pad)
            with args.output.open('xb') as f:
                f.write(data)
    except FileExistsError:
        cli.error('the output file exists already')
    except UNSUPPORTED+(OSError,) as exc:
        cli.error('unsupported: '+str(exc))
    print(json.dumps(report, indent=2))


if __name__=='__main__':
    main()
