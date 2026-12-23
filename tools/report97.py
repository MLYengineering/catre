"""Predict the R21 mode geometry vectors from ReportName. Research path only."""
from struct import pack

from catre.body_modes import modes
from catre.centering import attrs
from catre.lineage import serial_fields
from catre.scope import need
from catre.sections import compact_at, end_of
from catre.spec_stream import ref
from tools.audit84 import NAMES, vectors

GEOMETRY = ('2DLine', '2DCircle', '2DPoint')
TABLES = NAMES[-7:]


def report(book, ea):
    """A typed 7C07 field and its value range relative to CATPrtCont."""
    row = book.rows[ea]
    need(row.kind in GEOMETRY, 'sketch primitive')
    data = attrs(book.data, row)
    key = ref(book.w, 'ReportName') + bytes.fromhex('d593e8e01c378281')
    if key not in data:
        return None
    at = data.index(key)
    need(data.count(key) == 1 and at > 0 and data[at-1] == 254, 'ReportName boundary')
    pos = at + len(key)
    value, stop = compact_at(data, pos)
    need(value > 0 and data[stop:stop+2] == b'\xfe\xfe', 'ReportName field')
    start = end_of(book.data, row.offset+7, row.end, 6) + 6
    return value, [start+pos, start+stop]


def predict(book, sketches):
    """Condition only on the ordered sketch serials. Never read mode ranks here."""
    tables = {name: [] for name in TABLES}
    need(len(set(sketches)) == len(sketches), 'duplicate sketch')
    for ea in sketches:
        book.oid(ea, 'PRTSketch')
        fields = serial_fields(book.rows[ea], book.w)
        axis = fields['AbsoluteAxis']
        need(book.owners[axis] == ea, 'support ownership')
        tables['sketches'].append(ea)
        tables['supports'].append(axis)
        tables['support_ids'].append(book.oid(axis, 'SketchSupport'))
        ranks = []
        for i in fields['_FtrList']:
            kind = book.rows[i].kind
            if kind not in GEOMETRY:
                continue
            item = report(book, i)
            if item is None:
                continue
            need(book.owners[i] == ea, 'geometry ownership')
            tables['geometry'].append(i)
            tables['geometry_ids'].append(book.oid(i, kind))
            ranks.append(item[0])
        need(ranks and sorted(ranks) == list(range(1, len(ranks)+1)), 'ReportName permutation')
        tables['counts'].append(len(ranks))
        tables['ordinals'].extend(ranks)
    return tables


def encode(tables):
    return b''.join(pack('<I%di' % len(tables[k]), len(tables[k]), *tables[k]) for k in TABLES)


def compare(book):
    """Check membership and ranks against the actual final seven mode tables."""
    data = book.regions[30].payload
    stored = vectors(data)
    expected = predict(book, stored['sketches'])
    need(all(expected[k] == stored[k] for k in TABLES), 'mode geometry disagreement')
    return expected


def project(book):
    """Start with the H-084 prediction from CATPrtCont alone and replace its tables."""
    baseline = modes(book.data)
    old = vectors(baseline)
    tables = predict(book, old['sketches'])
    prefix = len(baseline)-len(encode(old))
    return baseline, baseline[:prefix]+encode(tables)


def ordinal_span(tables, ea):
    """Half-open range in CATBRepModeContainer for one sketch's ordinals."""
    j = tables['sketches'].index(ea)
    first = sum(tables['counts'][:j])
    offset = 4 + sum(4+4*len(tables[k]) for k in NAMES[:NAMES.index('ordinals')])
    start = offset + 4 + 4*first
    return [start, start+4*tables['counts'][j]]
