"""H-174. Project H-162 objects and H-164 records into a read-only graph."""
from math import isfinite

from ._graph_model import Graph, Node, Reference, Scalar, legacy_kind
from ._older_links import LABELLED, Model
from ._older_records import LIMIT, REFERENCES, SCALARS, VALUE_REAL


def _scalar(obj):
    magnitude = obj.get('magnitude')
    if magnitude not in SCALARS:
        return None
    if obj['value_type'] not in VALUE_REAL:
        raise ValueError('unsupported scalar encoding')
    value = obj['value']
    if value is not None and not isfinite(value):
        raise ValueError('nonfinite scalar')
    # The E6 real prefix precedes the double. E7/E8/E9 have no value bytes.
    return Scalar(magnitude, value, None if value is None else obj['value_at'] + 1)


def _resolve(model, found, active, budget):
    """Preserve list order. A missing member invalidates the entire reference."""
    targets = []
    indirect = False

    def visit(item, depth):
        nonlocal indirect
        budget[0] -= 1
        if budget[0] < 0:
            raise ValueError('link expansion limit')
        if depth > 32:
            return False
        if isinstance(item, int):
            if item not in model.objects:
                return False
            targets.append(item)
            return True
        if isinstance(item, list):
            return all(visit(one, depth + 1) for one in item)
        # A document, a description and a nested selector have no unambiguous
        # local serial. Never substitute the owner's serial for its result.
        if isinstance(item, dict) and isinstance(item.get('indirect'), int):
            indirect = True
            # Do not activate a stored link on an empty field by following it indirectly.
            return visit(active.get((item['indirect'], item['field'])), depth + 1)
        return False

    if not visit(found, 0) or not targets:
        return (), 'unresolved'
    mode = 'indirect' if indirect else 'list' if isinstance(found, list) else 'direct'
    return tuple(targets), mode


def decode(spec: bytes) -> Graph:
    """Offsets are relative to the specification payload, before the link section."""
    if len(spec) > LIMIT:
        raise ValueError('legacy specification size limit')
    model = Model(spec)
    reader = model.reader
    if len(model.objects) != len(reader.objects):
        raise ValueError('duplicate serial')
    nodes, fields, active = [], {}, {}
    for serial, obj in model.objects.items():
        rec = model.record[serial]
        if rec['owner'] is not None and rec['owner'] not in model.objects:
            raise ValueError('missing owner')
        kind = obj.get('kind_name') or rec.get('kind_name')
        if not kind and obj.get('kind_index') and isinstance(obj.get('kind'), bytes):
            kind = legacy_kind(obj['kind'])
        stale = None if obj['flag'] is None else model.stale(serial)
        seen = set()
        for field in obj['fields']:
            if field['type'] not in (*REFERENCES, LABELLED):
                continue
            name = field['name']
            if name in seen:
                raise ValueError('duplicate reference field')
            seen.add(name)
            stored = field['mode'] is not None
            if stored and name not in rec['links']:
                continue
            fields[serial, name] = field
            if not stored:
                active[serial, name] = rec['links'].get(name)
        opaque = not seen.issuperset(rec['links'])
        nodes.append(Node(serial, kind, obj['role'], rec['owner'], obj['at'], obj['end'],
                          stale, _scalar(obj), opaque))
    refs = []
    budget = [len(spec)]  # Bound expansion even for repeated indirect lists.
    for (serial, name), field in fields.items():
        found = model.record[serial]['links'].get(name)
        targets, resolution = _resolve(model, found, active, budget)
        if found is None and not field['operand']:
            resolution = 'zero_operand'
        elif found == []:
            resolution = 'empty_list'
        refs.append(Reference(serial, name, targets, field['marker'], field['type'],
                              field['marker_at'], resolution, stored_only=field['mode'] is not None))
    return Graph(spec[:4].decode('ascii'), reader.version, tuple(nodes), tuple(refs))
