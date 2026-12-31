"""Cross-check a framed SDK graph against H-165 and its stored rosters.

Framing, serials, dictionary, compact numbers and the fallback reader
for roster members are shared. H-165 reads populated reference prefixes
backwards and checks object headers to their end. The target check compares evidence in two different records. It
never fills in a missing link from an operand or certifies an edit.
"""
from collections import Counter
from struct import error as StructError, pack
from types import SimpleNamespace

from catre.synchro import links
from tools import crosscheck165, editor156, profile98, records165, scalar165


_SCALARS = ('LENGTH', 'ANGLE')
_UNREADABLE = (ValueError, IndexError, StructError)


def check(raw, graph):
    """Counters only, with no names or identifiers from the document."""
    spec, = (e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont')
    return check_spec(spec, graph)


def _owners(previous, row, words, nodes, counts):
    """Compare the child's 7C09 owner to a separate 7C0A membership.

    Keep both decoders on the same denominator. An absent, unreadable
    or indirect roster supplies no membership evidence.
    """
    try:
        members = links(row, words).get('_FtrList')
    except _UNREADABLE:
        members = None
    if not isinstance(members, list):
        counts['rosters_unverified'] += 1
        return
    for child in members:
        if child not in previous.rows:
            counts['roster_dangling'] += 1
            continue
        prior = editor156.parent(previous, child)
        if prior is None:
            counts['owners_previous_missing'] += 1
        elif prior != row.serial:
            counts['owners_previous_disagreed'] += 1
        if child not in nodes or nodes[child].owner is None:
            counts['owners_unverified'] += 1
        else:
            counts['owners_checked'] += 1
            if nodes[child].owner != row.serial:
                counts['owners_disagreed'] += 1


def check_spec(spec, graph):
    if spec[:4] != b'OSMX':
        raise ValueError('requires a framed specification')
    rows, words = crosscheck165.records(spec)
    nodes = {n.serial: n for n in graph.nodes}
    counts = Counter()

    def compare(key, agrees):
        counts[key + '_checked'] += 1
        if not agrees:
            counts[key + '_disagreed'] += 1

    # Compare one marker site once, including missing and duplicate edges.
    observed = {}
    for edge in graph.references:
        if edge.stored_only:
            continue
        if edge.offset in observed:
            counts['references_extra'] += 1
        observed[edge.offset] = edge
    extra = len(graph.nodes) - len(nodes.keys() & rows.keys())
    if extra:
        counts['rows_extra'] += extra

    ordinary = {i: row for i, row in rows.items()
                if row.kind != 'CATCatalogManager' and spec[row.offset+6] != 3}
    try:
        # A partial ID table cannot prove uniqueness.
        ids = scalar165.identifiers(spec, ordinary, words)
    except _UNREADABLE:
        ids = {}
    freq = Counter(ids.values())
    previous = SimpleNamespace(spec=spec, rows=rows)
    unknown = set()
    for i, row in rows.items():
        node = nodes.get(i)
        compare('rows', node is not None and
                (node.start, node.end, node.kind, node.role) == (row.offset, row.end, row.kind, row.role))
        if i not in ordinary:
            continue
        flag = records165.flag(spec, row)
        compare('flags', node is not None and node.stale == bool(spec[flag] & 4))
        if row.kind in _SCALARS:
            try:
                head = scalar165._header(spec, row)
                tag = scalar165._real_tag(spec, row, head.end(), words)
                short = spec[tag] in (0xe7, 0xe8, 0xe9)
                if short:
                    tail = spec[tag+1:row.end]
                    if tail and (len(tail) != 2 or tail[0] != 0x81):
                        raise ValueError('compact real trailer')
                else:
                    pos = scalar165._value_at(spec, row, head.end(), words)
            except _UNREADABLE:
                counts['scalars_unverified'] += 1
            else:
                value = node.scalar if node else None
                if short:
                    compare('compact_scalars', value is not None and value.kind == row.kind
                            and value.offset is None and value.value == 0xe8-spec[tag])
                else:
                    if pos + 10 == row.end and spec[pos+1] == 0xe6:
                        counts['scalars_with_decoy_tag'] += 1
                    compare('scalars', value is not None and value.kind == row.kind and value.offset == pos
                            and value.value is not None and pack('<d', value.value) == spec[pos:pos+8])
        try:
            refs = records165.references(spec, row, words)
        except _UNREADABLE:
            unknown.add(i)
            continue
        for ref in refs:
            edge = observed.pop(ref.offset, None)
            agrees = edge is not None and (edge.source, edge.field, edge.marker, edge.type) == (
                i, ref.name, ref.marker, ref.type)
            compare('references', agrees)
            if ref.name == '_FtrList':
                _owners(previous, row, words, nodes, counts)
            # Direct, single, synchronized input. Check only a length or
            # angle with a unique, non-reserved stored identifier.
            if not agrees or edge.resolution != 'direct' or ref.marker & 0x34 != 0x14:
                continue
            if len(edge.targets) != 1 or edge.targets[0] not in rows:
                counts['direct_input_shape_errors'] += 1
                continue
            target, = edge.targets
            if rows[target].kind not in _SCALARS:
                continue
            ident = ids.get(target)
            if ident in (None, 0, 0xffffffff) or freq[ident] != 1:
                counts['direct_scalar_inputs_unverified'] += 1
            else:
                compare('direct_scalar_inputs', ref.operand == ident)
    if unknown:
        counts['reference_rows_unverified'] += len(unknown)
    extra = sum(edge.source not in unknown for edge in observed.values())
    if extra:
        counts['references_extra'] += extra
    return counts
