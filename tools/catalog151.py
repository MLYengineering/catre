"""H-151. Resolve R21 specification types against document catalogs, offline."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from struct import error as StructError
from zipfile import ZipFile

from catre.archive import LE
from catre.check_document import read_regions
from catre.graph import compact_at, tables, uint
from catre.properties import FIN, REGISTRATION, doc_properties
from catre.scope import need
from catre.sections import end_of, section
from catre.spec_stream import HEADER
from tools.profile98 import catalog, entries

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT/'examples/session2/catre_session2.zip'
PROP = 'CATDocumentProperty'
BREP = bytes.fromhex('808998c700004e46364c066900098f57')
# Independent H-083 observations. Two distinct types can use the same family.
BREP_CODES = {'BrpRsur': 5, 'ShortBrpLocation': 8, 'BrpIRedge': 4}


@dataclass(frozen=True)
class Locator:
    family: bytes | None
    usage: int
    packet: bytes


def locators(data):
    """Walk the counted symbol frames and the trailing one-based index."""
    pos = 0

    def take(size):
        nonlocal pos
        need(size <= len(data)-pos, 'short symbol frame')
        pos += size
        return data[pos-size:pos]

    def expect(pattern):
        need(take(len(pattern)) == pattern, 'symbol framing')

    expect(REGISTRATION + b'4\x13CATDocumentProperty' + bytes.fromhex('800100000000220200000022'))
    count = uint(take(4), 0)
    expect(b'\0' + b'4\x11CATSymbolProperty')
    slots = []
    for i in range(count+1):
        start = pos
        expect(bytes.fromhex('e002000000002202000000'))
        if i == 0:
            expect(b'\0' + b'4\rCATOctetArray')
        expect(bytes.fromhex('e0030000000022'))
        n = uint(take(4), 0)
        frame = take(3*n)
        need(frame[::3] == b';'*n and frame[1::3] == b'\1'*n, 'symbol octets')
        raw = frame[2::3]
        if raw.startswith(b'\x11\x03'):
            family = raw[2:18]
            need(raw[18:28] == bytes(4)+b'\5CATIA', 'catalog locator')
            if family == BREP:
                need(raw[28:] == LE(36)+b'\5DocId\x1c\0\1\4File\4feat\x0f\0BrepAccess.feat',
                     'BrepAccess path')
        else:
            need(raw.startswith(b'\x01o'+bytes(4)+b'\rGenericLocate'), 'locator type')
            family = None
        expect(bytes.fromhex('9f2200000000220000000023'))
        usage = uint(take(4), 0)
        need(take(7)[::3] == b'!!\x9f', 'symbol flags')
        slots.append(Locator(family, usage, data[start:pos]))
    for i in range(1, count+1):
        expect(b'$'+LE(i))
    expect(FIN)
    need(pos == len(data), 'trailing symbols')
    return slots


def objects(spec, *, generated=False):
    """Read selectors from links, independently of the generator's type map."""
    (lo, stop, words), = tables(spec)
    need(lo == 0 and spec.startswith(HEADER), 'unsupported specification')
    need(uint(spec, len(HEADER)) == stop, 'specification directory')
    pos = len(HEADER)+4
    end = end_of(spec, pos, stop, 12)
    total, pos = compact_at(spec, pos+6)
    need(pos+total*54 == end, 'unsupported descriptor width')
    count, start = compact_at(spec, end)
    rows, _ = section(spec, start, stop, words)
    need(rows and rows[0].kind == 'CATCatalogManager', 'catalog manager')
    need(len({r.serial for r in rows}) == len(rows), 'duplicate serial')
    # In some development documents the watermark exceeds the largest live serial.
    last = max(r.serial for r in rows)
    need(last == count if generated else last <= count, 'object table')
    return rows[1:], [spec[i:i+54] for i in range(pos, end, 54)]


def streams(raw):
    need(sum(name == PROP and kind == 2 for name, kind, *_ in entries(raw)) == 1,
         'document property count')
    containers, props = catalog(raw)
    spec, = (c['payload'] for c in containers if c['type'] == 'CATPrtCont')
    return spec, props['CATIA1/'+PROP]


def broken_serials(raw):
    """Report only typed broken instances, even when the catalog was rewritten."""
    rows, _ = objects(streams(raw)[0])
    return [r.serial for r in rows if r.kind == 'CATSpecObject_Broken']


def inspect(raw):
    """Narrow generated layouts. Refuse ambiguous selectors and unsupported framing."""
    spec, prop = streams(raw)
    slots = locators(prop)
    rows, types = objects(spec, generated=True)
    need(all(row.kind != 'CATSpecObject_Broken' for row in rows), 'broken object')
    users = [[] for _ in types]
    for row in rows:
        index, end = compact_at(spec, row.link+8)
        need(1 <= index <= len(types) and end <= row.link_end, 'type selector')
        users[index-1].append(row)
    missing, counts = [], Counter()
    for descriptor, group in zip(types, users, strict=True):
        need(len({r.kind for r in group}) == 1, 'ambiguous or unused type')
        slot, end = compact_at(descriptor, 0)
        need(end == 1 and descriptor[1:8] == bytes.fromhex('e52e0000001103'), 'type frame')
        kind = group[0].kind
        family = descriptor[8:24]
        if family == BREP or kind in BREP_CODES:
            need(family == BREP and uint(descriptor, 31) == BREP_CODES.get(kind), 'BrepAccess type')
        if slot >= len(slots) or slots[slot].family != family:
            missing.append(dict(kind=group[0].kind, slot=slot, serials=[r.serial for r in group]))
        else:
            counts[slot] += sum(2 + (r.kind == 'ConstraintDYS') for r in group)
    wrong = [i for i in sorted(counts) if counts[i] != slots[i].usage]
    return dict(descriptors=len(types), instances=len(rows), unresolved=missing, wrong_usage=wrong)


def candidate(side):
    """One variable on each public E29 input. No external documents or mixed controls."""
    from tools.k24 import assemble
    need(side in ('original', 'edited'), 'E29 pair only')
    with ZipFile(PACKAGE) as z:
        raw = z.read('E29_'+side+'.CATPart')
    spec, old = streams(raw)
    need(old == doc_properties('K7.CATPart', spec), 'unexpected baseline')
    new = doc_properties('K7.CATPart', spec, include_brep=True)
    regions = read_regions(raw)
    key, = (i for i, r in regions.items() if r.name == PROP)
    trial = assemble(regions, {key: new})
    check = inspect(trial)
    need(new != old and not check['unresolved'] and not check['wrong_usage'], 'catalog trial')
    before, after = entries(raw), entries(trial)
    changed = [a[0] for a, b in zip(before, after, strict=True) if a != b]
    need(changed == [PROP] and assemble(read_regions(trial), {key: old}) == raw, 'isolation')
    return raw, trial


def public_controls(folder):
    """The forty pinned H-083 development inputs, in a separate read-only comparison."""
    from tools.audit83 import inputs
    packet = locators(streams(candidate('original')[1])[1])[16].packet
    distribution = Counter()
    exact = absent = 0
    for _, _, raw in inputs(folder):
        spec, prop = streams(raw)
        rows, types = objects(spec)
        live = 0
        for row in rows:
            if row.kind in BREP_CODES:
                index, _ = compact_at(spec, row.link+8)
                need(1 <= index <= len(types) and types[index-1][8:24] == BREP, 'BrepAccess type')
                need(uint(types[index-1], 31) == BREP_CODES[row.kind], 'BrepAccess code')
                live += 1
        slots = locators(prop)
        found = [i for i, s in enumerate(slots) if s.family == BREP]
        if not live:
            need(not found and all(d[8:24] != BREP for d in types), 'unexpected catalog')
            absent += 1
            continue
        need(found == [16] and slots[16].usage == 2*live, 'BrepAccess references')
        selectors = {compact_at(d, 0)[0] for d in types if d[8:24] == BREP}
        need(selectors == {16}, 'BrepAccess slot')
        distribution[slots[16].usage] += 1
        exact += slots[16].packet == packet
    return dict(absent=absent, usage=dict(distribution), exact_packets=exact)


def survey():
    tally = Counter()
    failures = {}
    with ZipFile(PACKAGE) as z:
        for name in sorted(z.namelist()):
            if not name.endswith('.CATPart'):
                continue
            result = inspect(z.read(name))
            tally.update(files=1, descriptors=result['descriptors'], instances=result['instances'])
            need(not result['wrong_usage'], 'unexpected resolved usage')
            if result['unresolved']:
                failures[name] = result['unresolved']
    for path in sorted((ROOT/'examples/native').glob('K5_*.CATPart')):
        result = inspect(path.read_bytes())
        need(not result['unresolved'] and not result['wrong_usage'], 'example catalog')
        tally['circle_controls'] += 1
    trials = {}
    for side in ('original', 'edited'):
        raw, trial = candidate(side)
        trials[side] = dict(sha256=sha256(trial).hexdigest(),
                            added_bytes=len(trial)-len(raw), changed_streams=[PROP],
                            byte_reversible=True)
    return dict(scope='R21 synthetic inputs only', counts=dict(tally), unresolved=failures,
                trials=trials, native_trial='untested')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    case = cli.add_mutually_exclusive_group()
    case.add_argument('--check', type=Path, help='one generated R21 input')
    case.add_argument('--saved', type=Path, help='count explicit broken objects in one R21 save')
    case.add_argument('--dev83', type=Path, help='optional SHA-named H-083 development directory')
    args = cli.parse_args()
    try:
        if args.check:
            report = inspect(args.check.read_bytes())
        elif args.saved:
            report = dict(broken_objects=len(broken_serials(args.saved.read_bytes())))
        else:
            report = public_controls(args.dev83) if args.dev83 else survey()
    except (OSError, ValueError, IndexError, KeyError, StructError):
        cli.exit(2, 'Unreadable input, failed invariant or unsupported layout. No verdict.\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    if (args.check and (report['unresolved'] or report['wrong_usage'])) or report.get('broken_objects'):
        raise SystemExit(1)
