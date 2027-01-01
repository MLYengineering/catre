"""H-178-step. Check learned R21 reference encodings and concrete generated bindings."""
from collections import Counter
import json
from pathlib import Path
import struct

from tools import rows172
from .check_document import read_regions
from .scope import need
from .synchro import SYNCED

_TABLE = Path(__file__).resolve().parents[1]/'state/h176.json'
_OPERATIONS = ('Pad', 'Pocket', 'Hole')
_CORE = (*_OPERATIONS, 'HoleLimit', 'PRTSketch', 'MechanicalPartProperties')
_REFERENCES = ('StartLimit', 'EndLimit', 'Profile', 'Sketch', 'ResultIN', 'ResultOUT')


def _encodings(objects, record):
    """Use only the six fixed reference fields of each up-to-date operation.

    A missing or no longer supported rule makes this check unavailable.
    Ownerless spare limits and indirect body results are separate diagnostics.
    """
    demoted = {(r['object'], r['field']) for r in record['leave_one_design_out']['checks_that_fired']}
    count = 0
    for obj in objects.values():
        kind = obj['kind']
        if kind not in _OPERATIONS:
            continue
        need(obj['role'] == kind, 'unknown operation role')
        rules = {f['name']: f for f in record['table']['R21'][kind]['fields']}
        for name in _REFERENCES:
            rule = rules[name]
            need(rule['designs'] >= 3 and not rule['missing_rows'] and (kind, name) not in demoted
                 and rule['multiplicity'] == 'one', 'insufficient R21 reference evidence')
            field, = [f for f in obj['fields'] if f['name'] == name]
            need([format(field['type'], '02x')] == rule['type'] and [field['tag']] == rule['tag']
                 and [format(field['marker'], '02x')] == rule['marker']['up to date'],
                 'R21 reference encoding mismatch for '+kind+'.'+name)
            count += 1
    return count


def _observations(objects, links, table):
    """Count invariant field omissions, spare limits and indirect body results.

    A bounded comparison with published design counts, not a reconstruction
    of the private training set. Several findings can concern the same row.
    """
    missing, affected = Counter(), set()
    core = indirect = spare = 0
    for i, obj in objects.items():
        kind = obj['kind']
        if kind not in _CORE:
            continue
        key = kind if obj['role'] == kind else kind+'|'+obj['role']
        entry = table[key]
        core += 1
        present = {f['name'] for f in obj['fields']}
        for f in entry['fields']:
            if f['designs'] >= 3 and not f['missing_rows'] and f['name'] not in present:
                missing[kind+'.'+f['name']] += 1
                affected.add(i)
            if (kind == 'MechanicalPartProperties' and f['name'] == 'ResultIN'
                    and isinstance(links[i]['ResultIN'], tuple)
                    and 'field ResultOUT of another object' not in f['leads_to']):
                indirect += 1
                affected.add(i)
        if kind == 'HoleLimit' and 'no owner' not in entry['owned_by'] and obj['owner'] is None:
            spare += 1
            affected.add(i)
    return dict(h176_core_rows=core, h176_missing_fields=dict(missing),
                h176_indirect_results=indirect, h176_unexpected_ownerless=spare,
                h176_observations=sum(missing.values())+indirect+spare, h176_distinct_rows=len(affected))


def _bindings(objects, links, *, slotted=False):
    kinds = {s: o['kind'] for s, o in objects.items()}
    fields = {s: {f['name']: f for f in o['fields']} for s, o in objects.items()}

    def member(owner, child, kind):
        need(kinds[child] == kind and objects[child]['owner'] == owner
             and links[owner]['_FtrList'].count(child) == 1, 'wrong '+kind+' owner or roster')
        return child

    def operand(i, name, ident):
        field = fields[i][name]
        need(field['marker'] & SYNCED and field['operand'] == ident, 'wrong '+name+' identifier')

    def owned(i, name, kind):
        child = member(i, links[i][name], kind)
        operand(i, name, objects[child]['ident'])
        return child

    def length(limit):
        number = member(limit, links[limit]['Length'], 'LENGTH')
        need(objects[number].get('magnitude') == 'LENGTH', 'wrong length magnitude')
        # A stored-only through limit can hold a slot number instead of a synchronized ID.
        if fields[limit]['Length']['marker'] & SYNCED and objects[number]['ident']:
            operand(limit, 'Length', objects[number]['ident'])

    part, = [i for i in kinds if kinds[i] == 'MechanicalPart']
    body = member(part, links[part]['MainTool'], 'MechanicalTool')
    roster = links[body]['_FtrList']
    for i in roster:
        need(kinds[i] in (*_OPERATIONS, 'PRTSketch'), 'unsupported body member')
        member(body, i, kinds[i])
    chain = [i for i in roster if kinds[i] in _OPERATIONS]
    operations = [kinds[i] for i in chain]
    holes = ['Hole']*operations.count('Hole')
    if slotted:
        from . import feature_groups, section_profile, slot_spec

        need(1 <= operations.count('Pocket') <= 5 and len(holes) <= slot_spec.MAX_POLYGON_HOLES,
             'unsupported slotted chain')
        if len(holes) > feature_groups.MAX_THROUGH:
            profile = owned(chain[0], 'Profile', 'Profile')
            sketch, = links[profile]['ProfileList']
            members = [kinds[n] for n in links[sketch]['_FtrList']]
            need(members.count('2DLine') in section_profile.SHARP_SIDES and '2DCircle' not in members,
                 'extended drilling requires a straight polygon')
        expected = ['Pad'] + holes + ['Pocket']*operations.count('Pocket')
    else:
        expected = ['Pad'] + ['Pocket']*int('Pocket' in operations) + holes
    need(set(chain) == {i for i in kinds if kinds[i] in _OPERATIONS} and operations == expected,
         'incomplete or unordered feature roster')
    previous, solid = None, 0
    starts = set()
    for i in chain:
        row = links[i]
        need(row.get('ResultIN') == previous, 'wrong ResultIN predecessor')
        operand(i, 'ResultIN', solid)
        if kinds[i] == 'Hole':
            start = owned(i, 'StartLimit', 'HoleLimit')
            starts.add(start)
            end = owned(i, 'EndLimit', 'SimpleLimit')
            need(links[end]['Init'] == (i, 'ResultIN'), 'wrong limit predecessor')
            operand(end, 'Init', solid)
            owned(i, 'Sketch', 'PRTSketch')
        else:
            profile = owned(i, 'Profile', 'Profile')
            sketch, = links[profile]['ProfileList']
            member(body, sketch, 'PRTSketch')
            operand(profile, 'ProfileList', objects[sketch]['ident'])
            length(owned(i, 'EndLimit', 'Limit'))
            length(owned(i, 'StartLimit', 'Limit'))
        solid = objects[owned(i, 'ResultOUT', 'Solid')]['ident']
        previous = i, 'ResultOUT'
    props, = [i for i in kinds if kinds[i] == 'MechanicalPartProperties']
    need(links[part]['CurrentFeature'] == chain[-1] and links[body]['ResultOUT'] == previous
         and links[props]['ResultIN'] == (body, 'ResultOUT'), 'wrong terminal result')
    operand(body, 'ResultOUT', solid)
    operand(props, 'ResultIN', solid)
    limits = {i for i in kinds if kinds[i] == 'HoleLimit'}
    for limit in limits:
        length(limit)
        owners = [i for i in chain if limit in links[i]['_FtrList']]
        expected = [objects[limit]['owner']] if limit in starts else []
        need(owners == expected and (owners or objects[limit]['owner'] is None), 'unbound HoleLimit')
    return dict(operations=operations, owned_hole_limits=len(starts), ownerless_hole_limits=len(limits-starts))


def check(raw: bytes, *, slotted=False) -> dict:
    """Fail closed on unread rows or inconsistent bindings. Return aggregate evidence only."""
    try:
        spec = read_regions(raw)[16].payload
        need(b'V5R21SP' in spec[:256], 'expected R21 specification')
        doc = rows172.Spec(spec)
        need(doc.count == len(doc.spans), 'incomplete object count')
        need(len(doc.visual()) == doc.count, 'incomplete display attributes')
        objects, links = {}, {}
        for idx in range(doc.count):
            obj, link, _, _ = doc.row(idx)
            need(not obj.get('opaque') and not link.get('opaque'), 'opaque specification row')
            serial = obj['serial']
            need(serial == idx+1, 'missing or misordered generated object serial')
            objects[serial] = dict(obj, owner=link['owner'])
            links[serial] = link['links']
        record = json.loads(_TABLE.read_text(encoding='utf8'))
        return dict(rows_expected=doc.count, rows_checked=len(objects), skipped_rows=0, opaque_rows=0,
                    native_edit_verified=False, h176_references_checked=_encodings(objects, record),
                    **_bindings(objects, links, slotted=slotted), **_observations(objects, links, record['table']['R21']))
    except (rows172.Stop, IndexError, KeyError, TypeError, AttributeError, struct.error,
            RecursionError, OverflowError, OSError) as exc:
        raise ValueError('incomplete R21 structure or missing binding') from exc
