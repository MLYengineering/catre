"""H-195. A candidate source serial in a 7C09 head, checked against a second link."""
from collections import Counter

from catre.graph import compact_at
from catre.synchro import INPUT, SYNCED
from tools import complete169, pending149


def head(data):
    """(Candidate source, owner) on the observed forms, excluding the 7C09 frame prefix."""
    if not data or data[0] not in (0x14, 0x54, 0x16, 0x56):
        return None, None
    if data[0] & 2:
        _, p = compact_at(data, 1)
    elif data[1:2] == b'\x00':
        p = 2
    else:
        return None, None
    source, p = compact_at(data, p)
    owner, p = compact_at(data, p)
    if data[0] & 0x40:
        _, p = compact_at(data, p)
    if p != len(data):
        raise ValueError('unexpected head extent')
    return source, owner


def slots(part, serial):
    row = part.rows[serial]
    end = row.link_end-len(row.data)-7
    if part.spec[end:end+2] != b'|\x0a':
        raise ValueError('missing relationship frame')
    return head(part.spec[row.link+6:end])


def measure(part):
    counts = Counter()
    for i, fields in part.state.fields.items():
        for f in fields:
            if (f.empty or f.type not in pending149.REFERENCES
                    or f.marker & (SYNCED | INPUT) != (SYNCED | INPUT)):
                continue
            j = part.state.links[i].get(f.name)
            if not isinstance(j, int) or j not in part.ids:
                continue
            src, owner = slots(part, j)
            if src is not None:
                counts['with_source'] += 1
                a, b = part.rows[src], part.rows[j]
                counts['earlier_same_kind_and_role'] += src < j and (a.kind, a.role) == (b.kind, b.role)
                if part.ids[j]:
                    counts['nonzero'] += 1
                    counts['matches_target'] += f.operand == part.ids[j]
                else:
                    counts['zero'] += 1
                    parent, _ = slots(part, i)
                    prior = [x.operand for x in part.state.fields.get(parent, ()) if x.name == f.name]
                    counts['zero_owned'] += owner == i
                    counts['zero_parallel'] += part.state.links.get(parent, {}).get(f.name) == src
                    if f.operand:
                        counts['nonzero_stamp'] += 1
                        counts['source_id_plus_one'] += f.operand == part.ids[src]+1
                        counts['source_field_plus_one'] += prior == [f.operand-1]
                    else:
                        counts['zero_stamp'] += 1
            if part.ids[j]:
                continue
            hits = complete169.by_identifier(part, i, f)
            if not hits or j in hits:
                continue
            other, = hits
            counts['zero_unique_other'] += 1
            counts['other_same_role'] += part.rows[other].role == part.rows[j].role
            roster = part.state.links[i].get('_FtrList')
            counts['target_on_list'] += isinstance(roster, list) and j in roster
            if src is None:
                counts['without_source'] += 1
                counts['dimension_axis'] += f.name == 'CstAttr_DimensionAxis'
            else:
                parent, _ = slots(part, i)
                counts['parallel_link'] += owner == i and part.state.links.get(parent, {}).get(f.name) == src
                counts['other_source_plus_one'] += f.operand == part.ids[src]+1
    counts['parts_with_source'] = int(bool(counts['with_source']))
    counts['parts_zero_unique_other'] = int(bool(counts['zero_unique_other']))
    return counts
