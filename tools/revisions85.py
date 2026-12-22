"""Offline R21 paired-save observations. Uses only four SHA-named development inputs."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import pack

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.foundation import compact
from catre.graph import COMPACT, header_id, word
from catre.links import vector
from catre.scope import need
from catre.sections import compact_at, end_of
from catre.spec_stream import ref
from tools.mixed55 import Experiment
from tools.reorder72 import once, vocabulary
from tools.roster48 import DEV

PAIRS = {
    'plate': (DEV[4][0], DEV[3][0]),
    'version': ('c74e9eaf215756b3caffe7c838a507d0c1bc7312681bdb27d32ad942911d1211',
                'f0bc0143be70983947aa685ff6dd26df21fb3d1c82706b33df1cee5b071bebad')}
PARAMETER = 'CAA_VERSION_CHANGE'
TEXT = 'pad_length_and_parameter_changed'
# FE is a delimiter, never a one-byte key. Including it double-counts five
# BottomAngle fields on the plate because E4 82 also parses as an integer.
FIELD = re.compile(rb'(?:^|\xfe)(?P<key>\x32....|[\x34-\xfd])(?P<value>'+COMPACT+
                   rb')\xe8(?P<tag>[\xc4\xc8\xd4\xd8])\x17\x37\xfe(?=\xfe)', re.S)


@dataclass(frozen=True)
class Field:
    operand: int
    tag: int
    offset: int
    first: bool


def scan(data, base, words):
    """One bounded 7C07 payload. Preserve the position of the marker, not the key."""
    fields = {}
    for m in FIELD.finditer(data):
        label, _ = word(m['key'], 0, words)
        need(label not in fields and ref(words, label)==m['key'], 'ambiguous field')
        value, _ = compact_at(m['value'], 0)
        need(compact(value)==m['value'], 'noncanonical field operand')
        fields[label] = Field(value, m['tag'][0], base+m.start('tag'), m.start('key')==0)
    return fields


def headers(e):
    ids = {}
    for i, row in e.rows.items():
        if row.kind=='CATCatalogManager':
            continue
        end = end_of(e.s, row.offset+7, row.end, 6)
        ids[i] = header_id(e.s[row.offset+13:end], e.w)
    positive = [oid for oid in ids.values() if oid]
    need(len(positive)==len(set(positive)), 'duplicate positive header ID')
    return ids


def serial(e, i, name):
    """Resolve an independent 7C0A target, including an indirect result path."""
    if e.rows[i].kind=='SolveManager':
        tail = e.rows[i].data
        if tail.startswith(ref(e.w, 'Constraints')):
            _, tail = indexed(tail, e.w, 'Constraints')
        _, tail = indexed(tail, e.w, 'OutputGeoms')
        label, p = word(tail, 0, e.w)
        target, p = compact_at(tail, p)
        need(label==name=='AbsoluteAxis' and p==len(tail), 'solver link')
        return target
    seen = set()
    while (i, name) not in seen:
        seen.add((i, name))
        target = e.fields(i)[name]
        if isinstance(target, int):
            return target
        need(isinstance(target, tuple), 'non-scalar link')
        i, name = target
    raise ValueError('cyclic indirect reference')


def references(e):
    fields, targets = {}, {}
    for i in e.rows:
        for name, f in scan(*e.value(i), e.w).items():
            fields[i, name] = f
            # One-byte operands 1 and 2 have no matching positive header
            # IDs here. Keep them in the count without assuming an ID.
            if f.operand>=80:
                targets[i, name] = serial(e, i, name)
            else:
                need(f.operand in (1, 2), 'unexpected one-byte operand')
    return fields, targets


def height(e):
    pad = e.chain[0].operation
    limit = e.fields(pad)['EndLimit']
    length = e.fields(limit)['Length']
    n = e.node(length, 'LENGTH')
    need(e.owners[length]==limit and e.owners[limit]==pad and e.rows[limit].kind=='Limit'
         and n.role=='Length' and n.payload is not None, 'Pad height path')
    return limit, length, e.base+n.payload


def dictionary(words, plate):
    out = list(words)
    out.remove('ShowNoShowStamp')
    out.insert(out.index('_UpdateRegister')+1, 'ShowNoShowStamp')
    if plate:
        i = out.index('values')
        need(out[i+1]=='father', 'source dictionary')
        out[i:i+2] = ['father', 'values']
    else:
        i = out.index('FromArtToShape')
        out[i:i] = ['String', PARAMETER, TEXT, 'ParameterSet']
    return out


def version_bodies(e, words, ids, fields, out):
    """Reconstruct only common 7C07 payloads and 7C0A bodies for the four-Pocket edit."""
    def key(name):
        return ref(words, name)

    def members(serials):
        return (key('_FtrList')+compact(len(serials))+b'\x81'+
                b''.join(compact(i)+compact(ids[i]) for i in serials))

    def packet(label, oid, tag):
        return key(label)+compact(oid)+bytes([0xe8, tag])+b'\x17\x37\xfe\xfe'

    def leading(buf):
        source = ref(e.w, '_FtrList')
        return key('_FtrList')+buf[len(source):] if buf.startswith(source) else buf

    last = e.chain[-1].operation
    pad = e.chain[0].operation
    body = e.fields(3)['_FtrList']
    stamp = 'ShowNoShowStamp'
    roster = '_FtrList'
    edits = {}
    for (ea, name), f in fields.items():
        if out[ea, name]!=(f.operand, f.tag):
            edits.setdefault(ea, []).append((packet(name, f.operand, f.tag), packet(name, *out[ea, name])))
    result = {}
    for i, row in e.rows.items():
        value, links = e.value(i)[0], row.data
        if i in (2, 3):
            target = 5 if i==2 else last
            suffix = b'\xe8\xf4\x1a\x37\xfe\xfe'
            value = once(value, ref(e.w, roster)+compact(e.node(target, e.rows[target].kind).ident)+suffix,
                         key(roster)+compact(ids[target])+suffix)
            # Retain the source stamp's operand and time, moving only the part stamp.
            lead = ref(e.w, stamp)+compact(len(body)+(3 if i==2 else 0))+b'\xe8\xc0\x1c\x37\x80'
            start = value.index(lead)
            stop = start+len(lead)+5
            need(stop<=len(value) and value[stop-1]==254, 'unexpected stamp extent')
            new = key(stamp)+value[start+1:stop]
            value = once(value, value[start:stop], b'' if i==2 else new)
            if i==2:
                # Rekey the moved range, including the class operand of MainTool.
                for name in ('_DefaultValuesObject', '_ReferencePlanes', 'CurrentFeature',
                             'MainTool', 'ExternalPartInputs', '_UpdateRegister'):
                    value = once(value, ref(e.w, name), key(name))
                prefix = key('MainTool')+b'\x82\xe8\xc0\x17'
                value = once(value, prefix+ref(e.w, 'MechanicalTool'), prefix+key('MechanicalTool'))
                value = value[:-1]+new+b'\xfe'
                planes = (9, 11, 13)
                links = (key('_PartProperties')+compact(5)+members((*planes, 3, 5, max(e.rows)+2))
                         +key('_DefaultValuesObject')+compact(4)+key('_ReferencePlanes')+vector(*planes)
                         +key('CurrentFeature')+compact(last)+key('MainTool')+compact(3))
            else:
                links = members(body)+key('ResultOUT')+b'\xfd'+compact(last)+key('ResultOUT')
        elif row.kind in ('Pad', 'Pocket'):
            value = once(value, ref(e.w, roster), key(roster))
            direction = key('Direction')+compact(e.fields(i)['Direction'])
            need(links.startswith(direction+ref(e.w, roster)), 'operation roster prefix')
            links = direction+leading(links[len(direction):])
        else:
            value, links = leading(value), leading(links)
        for before, after in edits.get(i, []):
            value = once(value, before, after)
        if i==pad:
            output, end = ('ResultOUT', 'EndLimit')
            x, y = (packet(name, *out[i, name]) for name in (output, end))
            value = once(value, x+y, y+x)
            x, y = (key(name)+compact(e.fields(i)[name]) for name in (output, end))
            need(links.count(x+y)==1, 'Pad result link order')
            links = links.replace(x+y, y+x)
        result[i] = value, links
    return result


def predict(e, plate):
    """Known-pair hypothesis. Only the source and declared edit enter this step."""
    kinds = ['Pad']+(['Hole']*5+['Pocket'] if plate else ['Pocket']*4)
    need([s.kind for s in e.chain]==kinds, 'unsupported chain')
    ids = headers(e)
    fields, targets = references(e)
    need(all(fields[k].operand==ids[i] for k, i in targets.items()), 'source reference')
    limit, length, _ = height(e)
    need(e.nodes[length].value==25, 'source height')
    affected = {(3, 'ResultOUT'), (5, 'ResultIN'), (limit, 'Length')}
    for step in e.chain:
        op = step.operation
        affected.add((op, 'ResultOUT'))
        if step.prior is not None:
            affected.add((op, 'ResultIN'))
        if step.kind in ('Pad', 'Hole'):
            affected.add((op, 'EndLimit'))
        if step.kind=='Hole':
            affected.add((e.fields(op)['EndLimit'], 'Init'))
    need(affected<=targets.keys(), 'missing path')
    # Empirical allocation order. Gaps +1 and +4 are unexplained.
    top = max(ids.values())
    revised = {length: top+2}
    if not plate:
        extra = max(e.rows)+1
        revised.update({extra: top+3, extra+1: top+5})
        order = [limit]+[i for step in e.chain for i in (step.operation, step.result)]+[3, 5, 2]
        revised.update({i: top+j for j, i in enumerate(order, 6)})
    out = {}
    for key, f in fields.items():
        oid, tag = f.operand, f.tag
        if key in affected:
            need(tag==(0xd8 if key[1]=='ResultOUT' else 0xd4), 'source marker')
            if plate:
                tag ^= 0x10
            else:
                oid = revised[targets[key]]
        out[key] = (oid, tag)
    words = dictionary(e.w, plate)
    bodies = None if plate else version_bodies(e, words, ids | revised, fields, out)
    return ids | revised, out, targets, words, bodies


def parameter(e, first):
    """Check the newly owned component, the string's role and its value token."""
    item, group = e.rows[first], e.rows[first+1]
    need((item.kind, item.role, group.kind)==('String', PARAMETER, 'ParameterSet')
         and e.owners[first]==first+1 and e.owners[first+1]==2, 'parameter ownership')
    need(group.data==ref(e.w, 'Components')+vector(first), 'parameter membership')
    pos = item.end-3
    need(e.s[pos-1:pos]==ref(e.w, 'String') and
         e.s[pos:item.end]==ref(e.w, TEXT)+b'\x81\x49', 'parameter value')
    return dict(name=item.role, text=TEXT, ea=first, value_key=[e.base+pos, e.base+pos+1])


def rosters(e, ids, tag):
    """The two enclosing 1A fields use a different marker family."""
    spans = []
    for owner, target in ((2, 5), (3, e.chain[-1].operation)):
        data, base = e.value(owner)
        key = ref(e.w, '_FtrList')
        packet = key+compact(ids[target])+b'\xe8'+bytes([tag])+b'\x1a\x37\xfe\xfe'
        need(data.count(packet)==1, 'enclosing roster')
        p = data.index(packet)
        need(p==0 or data[p-1]==254, 'roster boundary')
        links = e.rows[owner].data
        if owner==2:
            need(links.startswith(ref(e.w, '_PartProperties')+compact(5)), 'part properties')
            links = links[2:]
        items, _ = indexed(links, e.w, '_FtrList')
        need((target, ids[target]) in items and all(ids[i]==v for i, v in items), 'roster IDs')
        start = base+p+len(packet)-5
        spans.append([start, start+1])
    return spans


def compare(first, second, plate, plan):
    ids, expected, targets, words, bodies = plan
    a, b = Experiment(first), Experiment(second)
    old_ids = headers(a)
    need(headers(b)==ids, 'header ID prediction')
    need(b.w==words, 'dictionary prediction')
    need([(s.kind, s.operation, s.result) for s in a.chain]==
         [(s.kind, s.operation, s.result) for s in b.chain], 'different chain')
    left, _ = references(a)
    right, links = references(b)
    need(left.keys()==right.keys() and targets==links, 'serial target prediction')
    need(all((right[k].operand, right[k].tag)==v for k, v in expected.items()),
         'keyed packet prediction')
    limit, length, before = height(a)
    end, target, after = height(b)
    need((limit, length)==(end, target) and
         second[after:after+8]==pack('<d', 27 if plate else 31), 'height prediction')
    wrong = [k for k, i in links.items() if right[k].operand!=ids[i]]
    need(wrong==([(limit, 'Length')] if plate else []), 'unexpected stale target')
    added = None if plate else parameter(b, max(a.rows)+1)
    records = None
    if bodies is not None:
        records = {}
        for column, label, get in [(0, 'values', lambda e, i: e.value(i)[0]),
                                   (1, 'links', lambda e, i: e.rows[i].data)]:
            failed = [i for i in bodies if bodies[i][column]!=get(b, i)]
            need(not failed, f'{label} prediction failed at {failed}')
            records[label] = dict(exact=len(bodies), changed=sum(get(a,i)!=get(b,i) for i in bodies))
    spans = [rosters(a, old_ids, 0xf4), rosters(b, ids, 0xe4 if plate else 0xf4)]
    matches = vocabulary(b.w)==a.w
    need(matches==plate, 'unexpected H-072 transfer')
    # Strip the new parameter vocabulary before testing common keys.
    common = [w for w in vocabulary(b.w) if w in a.w]
    diff = [i for i, (x, y) in enumerate(zip(common, a.w, strict=True)) if x!=y]
    regions = read_regions(first), read_regions(second)
    same = {str(i): regions[0][i].payload==regions[1][i].payload for i in (20, 23, 36)}
    need(same['20']==same['23']==plate, 'CGM or history equality')
    transitions = Counter(f'{f.tag:02x}->{right[k].tag:02x}' for k, f in left.items())
    changed = {}
    for (ea, name), f in left.items():
        g = right[ea, name]
        if (f.operand, f.tag)!=(g.operand, g.tag):
            changed[f'{ea}.{name}'] = [f.offset, g.offset, f.operand, g.operand]
    return dict(rows=[len(a.rows), len(b.rows)], words=[len(a.w), len(b.w)],
                reverse_h072_dictionary=matches, reverse_common_mismatch=diff,
                chain=[s.operation for s in a.chain], pad_length_ea=length,
                mm=[a.nodes[length].value, b.nodes[length].value],
                height_spans=[[p, p+8] for p in (before, after)], parameter=added,
                changed_or_added_ids={str(i): oid for i, oid in ids.items() if old_ids.get(i)!=oid},
                fields=len(left), initial_fields=sum(f.first for f in left.values()),
                serial_targets=len(links), mismatches=list(map(list, wrong)),
                transitions=dict(sorted(transitions.items())),
                common_bodies=records,
                changed_columns=['source_tag_offset', 'target_tag_offset', 'old_operand', 'new_operand'],
                changed=changed, enclosing_tag_spans=spans, same_region_payload=same)


def audit(folder):
    def load(digest):
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest, 'wrong development input')
        return raw
    report = {}
    for name, (source, dest) in PAIRS.items():
        first = load(source)
        plan = predict(Experiment(first), name=='plate')
        item = compare(first, load(dest), name=='plate', plan)
        report[name] = dict(sha256=[source, dest], **item)
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    print(json.dumps(audit(cli.parse_args().directory), indent=2))
