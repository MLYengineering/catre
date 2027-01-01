"""H-156: change one parameter of any CATPart and verify the change from the files alone.

    parameters(raw)            every scalar with its value, what refers to it and what depends on it
    edit(raw, serial, value)   a copy with that parameter set and marked as pending, at fixed width
    verify(raw, made, ...)     checks that use the original and the bytes, not the writer's own reading

The edit leaves the solid as it is. CATIA has to update the part. That a plain update takes such a
part is confirmed for one case on one installation: see formats/h149.md. This tool never starts CATIA.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import error as struct_error, pack
import sys
import time

from catre.graph import compact_at, header_id, uint, word
from catre.synchro import parts
from catre.synchro import INPUT, STALE, SYNCED, flag_at
from tools import pending149, profile98
from tools.pending149 import Part, Refused, apply, plan
from tools.marks160 import marks
from tools.reach154 import LIMIT, release

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h156.json'
ERRORS = (Refused, ValueError, IndexError, KeyError, RecursionError, OverflowError)


# Roles that CATIA shows under another name in its list of parameters. From the second native session.
SHOWN_AS = {'ThreadingDepth': 'Tap depth', 'DiameterThread': 'Tap diameter', 'Pas': 'Pitch', 'Step1': 'Spacing1',
            'Step2': 'Spacing2', 'AngleXY': 'RotationAngle', 'IntOffset': 'InsideThickness',
            'ExtOffset': 'OutsideThickness'}
ALIAS = re.compile(rb'(?:^|\xfe)(\x32....|[\x34-\xfd])..\xe8\xc0\x12[\x36\x37]', re.S)
OWNED = (0x14, 0x54, 0x12, 0x52)


def alias(part, i):
    """The name a user or CATIA gave an object, kept as the word behind its MMAlias attribute."""
    row = part.rows[i]
    _, body, end = parts(part.spec, row)
    attributes = part.spec[body:end]
    for m in ALIAS.finditer(attributes):
        try:
            if word(attributes, m.start(1), part.words)[0] == 'MMAlias':
                return word(attributes, m.end(), part.words)[0]
        except (ValueError, IndexError):
            continue
    return None


def parent(part, i):
    """The object that owns this one: the second number of its field head, where the head is an owned one."""
    row = part.rows[i]
    head = part.spec[row.link+6:row.link_end]
    if not head or head[0] not in OWNED:
        return None
    try:
        _, j = compact_at(head, 2)
        return compact_at(head, j)[0]
    except (ValueError, IndexError):
        return None


def names(part):
    """serial -> the name of each scalar as CATIA lists it: Part\\Body\\Feature\\...\\Parameter.

    Every step is the stored name of an object, or else the name CATIA gives by default: the kind and a
    running number, PartBody for the main body. A sketch constraint is called by the role of its
    dimension, and all constraints of a part share one count. A set of parameters is no step of its own.
    Only objects that hang under the part are counted and named. A scalar that does not is not listed
    by CATIA and gets no name here.
    """
    up = {i: parent(part, i) for i in part.rows}
    kids = {}
    for i, j in up.items():
        kids.setdefault(j, []).append(i)

    def chain(i):
        out, seen = [], set()
        while i is not None and i in part.rows and i not in seen:
            seen.add(i)
            out.append(i)
            i = up[i]
        return out

    hangs = {i for i in part.rows if part.rows[chain(i)[-1]].kind == 'MechanicalPart'}
    counts, default = Counter(), {}
    for i, row in part.rows.items():
        if i not in hangs:
            continue
        label = group = row.kind
        if row.kind == 'ConstraintDYS':
            roles = [part.rows[k].role for k in kids.get(i, ()) if part.rows[k].kind in pending149.SCALARS]
            label = roles[0] if roles else row.kind
        counts[group] += 1
        default[i] = f'{label}.{counts[group]}'

    def name(i):
        row = part.rows[i]
        if row.kind == 'MechanicalPart':
            return row.role
        given = alias(part, i)
        if row.kind in pending149.SCALARS:
            return given or SHOWN_AS.get(row.role, row.role)
        if row.kind in ('HybridBody', 'MechanicalTool'):
            return given or 'PartBody'
        return given or default[i]

    out = {}
    for i, row in part.rows.items():
        if row.kind in pending149.SCALARS and i in hangs:
            steps = [j for j in chain(i) if part.rows[j].kind != 'ParameterSet']
            out[i] = '\\'.join(name(j) for j in reversed(steps))
    return out


def owner(part, i):
    """The object and field through which a parameter is used: the first synchronized input that leads to it."""
    for j, items in part.state.fields.items():
        for f in items:
            if f.type in pending149.REFERENCES and not f.empty and f.marker & INPUT and i in part.target(j, f):
                return part.rows[j].kind, f.name
    return None


def parameters(raw):
    """Every LENGTH and ANGLE of a part. `editable` says whether this tool would change it."""
    part = Part(raw)
    named = names(part)
    out = []
    for i, row in part.rows.items():
        if row.kind not in pending149.SCALARS:
            continue
        item = dict(serial=i, name=named.get(i), kind=row.kind, role=row.role, set=False, compact=False,
                    value=None, used_by=None, depends=[], editable=False, reason=None, by_identifier=False)
        try:
            slot = part._scalar(row)
        except ERRORS as exc:
            item['reason'] = 'not read: '+str(exc)[:40]
            out.append(item)
            continue
        # The historical 'set' counts full-width payloads. Readability and
        # permission to patch bytes are distinct, even for an E6 double.
        item.update(value=slot.value, compact=slot.offset is None, set=slot.offset is not None)
        if item['compact']:
            item['reason'] = 'compact real has no fixed-width edit slot'
        elif part.pending:
            item['reason'] = 'part is already pending'
        elif part.driver(i):
            item['reason'] = 'driven by a relation: '+part.driver(i)
        else:
            try:
                part.header(i)  # An edit also needs a known identifier and clock.
                cleared, stale = plan(part, {i})
                item['used_by'] = owner(part, i)
                item['depends'] = sorted(Counter(part.rows[j].kind for j in stale).items())
                # A link of the part was not read and its target taken from the identifier instead.
                item['by_identifier'] = bool(part.by_identifier)
                if not cleared:
                    item['reason'] = 'nothing depends on it'
                elif not any(part.rows[j].kind == 'MechanicalPart' for j in stale):
                    item['reason'] = 'does not reach the part'
                elif part.product_flag_at is None:
                    item['reason'] = 'product node not read'
                elif part.product_ident is None:
                    item['reason'] = 'product identifier not read'
                elif any(part.state.stale(j) for j in stale):
                    item['reason'] = 'something on the way is already stale'
                else:
                    item['editable'] = True
            except ERRORS as exc:
                item['reason'] = 'not read: '+str(exc)[:40]
        out.append(item)
    return out


def find(raw, name):
    """The serial of the parameter with this name. The name has to be CATIA's full name and unique."""
    found = [i for i, n in names(Part(raw)).items() if n == name]
    pending149.demand(len(found) == 1, 'no_such_parameter' if not found else 'name_not_unique')
    return found[0]


def edit(raw, serial, value, follow=False):
    """serial: the number of the parameter object, or its full name as CATIA lists it."""
    if isinstance(serial, str):
        serial = find(raw, serial)
    return apply(raw, {serial: value}, follow)


def listed_by_catia(report, prefix):
    """The lengths and angles that CATIA listed for one state in a session report: name -> number."""
    out, n = {}, 1
    while f'{prefix}.p{n}.name' in report:
        value = report.get(f'{prefix}.p{n}.value', '')
        for unit in ('mm', 'deg'):
            if value.endswith(unit):
                out[report[f'{prefix}.p{n}.name']] = float(value[:-len(unit)])
        n += 1
    return out


def compare_names(raw, wanted):
    """Our names against CATIA's list for the same part."""
    part = Part(raw)
    ours = names(part)
    back = {name: i for i, name in ours.items()}
    same = [n for n in wanted if n in back]
    values = Counter()
    for n in same:
        i = back[n]
        values['same_value' if abs(part.value(i)-wanted[n]) < 5e-4 else 'other_value'] += 1
        if part.unset(i):
            values['compact_values'] += 1
    return dict(catia=len(wanted), same_name=len(same), catia_only=sorted(set(wanted)-set(back)),
                ours_only=sorted(set(back)-set(wanted)), **values)


def expected(part, serial, follow=False):
    """The places in the specification that an edit of this parameter may change, from the original alone."""
    cleared, stale = plan(part, {serial}, follow)
    h = part.header(serial)
    return dict(markers=sorted(f.offset for f in cleared.values()),
                flags=sorted(flag_at(part.rows[i]) for i in stale),
                identifier=(h.ident_at, h.clock_at), second=(h.clock_at+1, h.clock_at+5),
                value=(h.value_at, h.value_at+8))


def verify(raw, made, serial, value, follow=False):
    """Each check is True, False, or None where it could not be made. `ok` needs every made check True."""
    checks = {}
    a = {e['type']: e['payload'] for e in profile98.catalog(raw)[0]}
    b = {e['type']: e['payload'] for e in profile98.catalog(made)[0]}
    checks['same_streams_and_lengths'] = len(raw) == len(made) and list(a) == list(b) and \
        all(len(a[k]) == len(b[k]) for k in a)
    if not checks['same_streams_and_lengths']:
        return dict(ok=False, checks=checks)
    checks['only_specification_and_product_differ'] = {k for k in a if a[k] != b[k]} == {'CATPrtCont', 'CATProdCont'}
    part = Part(raw)
    want = expected(part, serial, follow)
    x, y = a['CATPrtCont'], b['CATPrtCont']
    allowed = set(want['markers']) | set(want['flags'])
    for start, stop in (want['identifier'], want['second'], want['value']):
        allowed |= set(range(start, stop))
    differing = [i for i in range(len(x)) if x[i] != y[i]]
    checks['every_changed_byte_is_named'] = set(differing) <= allowed
    checks['every_marker_lost_only_its_synchronized_bit'] = all(y[i] == x[i] & ~SYNCED and x[i] & SYNCED
                                                               for i in want['markers'])
    checks['every_flag_gained_only_the_stale_bit'] = all(y[i] == x[i] | STALE and not x[i] & STALE
                                                        for i in want['flags'])
    checks['value_is_the_new_number'] = y[want['value'][0]:want['value'][1]] == pack('<d', float(value))
    checks['second_is_later'] = uint(y, want['second'][0]) > uint(x, want['second'][0])
    new = y[want['identifier'][0]:want['identifier'][1]]
    # New means: used by no object of the part and not by the product node, and neither 0 nor all ones.
    taken = set(part.ids.values()) | {0, 0xffffffff}
    if part.product_ident is not None:
        taken.add(part.product_ident)
    checks['identifier_is_new_in_the_part'] = part.product_ident is not None and \
        new != x[want['identifier'][0]:want['identifier'][1]] and \
        pending149.compact_at(new, 0)[0] not in taken
    # The identifier once more, by the header decoder of catre.graph, which shares no code with the one
    # that placed the edit. It has to see the old identifier in the original and the new one in the copy.
    try:
        row = part.rows[serial]
        head, body, _ = parts(x, row)
        old_seen = header_id(x[head:body-6], part.words, extended=True)
        new_seen = header_id(y[head:body-6], part.words, extended=True)
        checks['identifier_agrees_with_the_general_decoder'] = \
            old_seen == part.ids[serial] and new_seen == pending149.compact_at(new, 0)[0] != old_seen
    except (ValueError, IndexError, KeyError, struct_error):
        checks['identifier_agrees_with_the_general_decoder'] = None
    p, q = a['CATProdCont'], b['CATProdCont']
    at = part.product_flag_at
    checks['product_node_is_stale_and_nothing_else'] = [i for i in range(len(p)) if p[i] != q[i]] == [at] and \
        q[at] == p[at] | STALE
    # Read back with the reader, as a second opinion on the bytes above.
    again = Part(made)
    # Two properties of any part, pending or not, that do not use the plan (H-160): the part object is
    # stale exactly when the product node is, and every object with an input that is not synchronized is
    # stale. A mark that stops short of the part or skips an object on the way breaks one of them.
    before, after = marks(part), marks(again)
    if before['root_agrees'] and before['objects_with_an_open_input'] == before['of_them_stale']:
        checks['part_object_is_stale_with_the_product'] = after['root_agrees'] is True
        checks['every_object_with_an_open_input_is_stale'] = \
            after['objects_with_an_open_input'] == after['of_them_stale']
    else:
        checks['part_object_is_stale_with_the_product'] = checks['every_object_with_an_open_input_is_stale'] = None
    checks['reads_back_as_pending_with_the_value'] = again.pending and abs(again.value(serial)-float(value)) < 1e-9
    # Undo by the named places only.
    undone = bytearray(made)
    for i in differing:
        undone[part.spec_at+i] = x[i]
    undone[part.product_at+at] = p[at]
    checks['undone_by_the_named_places'] = bytes(undone) == raw
    try:
        rules = json.loads((ROOT/'state/h098_rules.json').read_text(encoding='utf8'))
        checks['population_rules_unchanged'] = \
            profile98.violations(rules, profile98.signature(raw)) == profile98.violations(rules, profile98.signature(made))
    except (ValueError, KeyError, IndexError, TypeError, struct_error, profile98.Unreadable):
        # The profile was made for R21. Where it cannot read a part, this check is not made.
        checks['population_rules_unchanged'] = None
    # H-169. In every state CATIA saved, no synchronized input points at an object with an open input and
    # no output of such an object is synchronized. Asked by the links alone and by identifiers alone,
    # neither of which the writer decides with. An edit may leave no more of them than its original has.
    from tools import complete169
    edited = Part(made)
    for way in ('links', 'identifier'):
        before = complete169.left(complete169.gaps(part, complete169.WAYS[way]))
        after = complete169.left(complete169.gaps(edited, complete169.WAYS[way]))
        checks[f'no_reference_is_left_at_a_changed_object_by_{way}'] = after[0] <= before[0] and after[1] <= before[1]
    return dict(ok=all(v for v in checks.values() if v is not None), checks=checks,
                changed_bytes=len(differing)+1, markers=len(want['markers']), flags=len(want['flags']))


def pick(items, count):
    """Up to `count` editable parameters, spread over the part and over different roles."""
    able = [p for p in items if p['editable']]
    seen, out = set(), []
    for p in able:
        key = (p['kind'], p['role'], p['used_by'])
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out[:count] if len(out) >= count else (out+[p for p in able if p not in out])[:count]


def new_value(value):
    """A different, plain number near the old one."""
    return round(value*1.25+1.0, 6) if abs(value) < 1e6 else value/2


def try_part(raw, count=3, follow=False):
    """Edit up to `count` parameters of one part, each in its own copy, and verify each."""
    try:
        items = parameters(raw)
        spec = Part(raw).spec
    except ERRORS as exc:
        return dict(read=False, reason=str(exc)[:50])
    out = dict(read=True, release=release(spec), scalars=len(items), set=sum(p['set'] for p in items),
               editable=sum(p['editable'] for p in items), reasons=dict(Counter(p['reason'] for p in items if p['reason'])),
               edits=[])
    for p in pick(items, count):
        value = new_value(p['value'])
        row = dict(serial=p['serial'], kind=p['kind'], role=p['role'], used_by=p['used_by'], old=p['value'], new=value,
                   by_identifier=p['by_identifier'])
        try:
            made = edit(raw, p['serial'], value, follow)
            row.update(verify(raw, made, p['serial'], value, follow))
        except ERRORS as exc:
            row.update(ok=False, refused=str(exc)[:50])
        out['edits'].append(row)
    out['verified'] = sum(e['ok'] for e in out['edits'])
    out['verified_by_links_alone'] = sum(e['ok'] and not e['by_identifier'] for e in out['edits'])
    return out


def survey(folder, count=3, limit=None, follow=False):
    folder = Path(folder)
    paths = sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() == '.catpart')
    if limit:
        paths = paths[:limit]
    started = time.time()
    by_release, failed_checks, refused, reasons, used = {}, Counter(), Counter(), Counter(), Counter()
    seen, parts, read, edited, verified_parts, edits, verified = set(), 0, 0, 0, 0, 0, 0
    digests = []
    guessed_parts = 0
    for path in paths:
        if path.stat().st_size > LIMIT:
            continue
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        parts += 1
        row = try_part(raw, count, follow)
        if not row['read']:
            reasons['part not read: '+row['reason']] += 1
            continue
        read += 1
        group = by_release.setdefault(row['release'], Counter())
        group['parts'] += 1
        group['with_an_editable_parameter'] += bool(row['editable'])
        group['editable_parameters'] += row['editable']
        reasons.update(row['reasons'])
        if row['edits']:
            edited += 1
        edits += len(row['edits'])
        verified += row['verified']
        if row['verified']:
            verified_parts += 1
            group['verified_parts'] += 1
            digests.append(digest)
            if not row['verified_by_links_alone']:
                group['of_them_only_with_a_target_found_by_identifier'] += 1
                guessed_parts += 1
        for e in row['edits']:
            if e['ok']:
                used[f"{e['kind']} {e['role']}"] += 1
            elif 'refused' in e:
                refused[e['refused']] += 1
            else:
                failed_checks.update(k for k, v in e['checks'].items() if v is False)
    return dict(distinct_parts=parts, read=read, parts_with_an_edit_tried=edited, parts_with_a_verified_edit=verified_parts,
                of_them_only_with_a_target_found_by_identifier=guessed_parts,
                edits_tried=edits, edits_verified=verified, by_release={k: dict(v) for k, v in sorted(by_release.items())},
                roles_edited=dict(used.most_common(25)), failed_checks=dict(failed_checks), refused=dict(refused.most_common(10)),
                reasons=dict(reasons.most_common(14)), seconds=round(time.time()-started),
                sha256_of_the_originals_with_a_verified_edit=sorted(digests))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    ls = sub.add_parser('list', help='the parameters of a part')
    ls.add_argument('part', type=Path)
    e = sub.add_parser('edit', help='write a copy with one parameter changed and pending')
    e.add_argument('part', type=Path)
    e.add_argument('serial', help='the number of the parameter object, or its full name')
    e.add_argument('value', type=float)
    e.add_argument('output', type=Path)
    e.add_argument('--follow', action='store_true',
                   help='H-170: also mark through a reference that has no link of its own. A candidate.')
    s = sub.add_parser('survey', help='edit and verify up to three parameters of every part of a folder')
    s.add_argument('folder', type=Path)
    s.add_argument('--count', type=int, default=3)
    s.add_argument('--limit', type=int)
    args = cli.parse_args(argv)
    try:
        if args.command == 'list':
            print(json.dumps(parameters(args.part.read_bytes()), indent=1))
        elif args.command == 'edit':
            raw = args.part.read_bytes()
            serial = int(args.serial) if args.serial.isdigit() else find(raw, args.serial)
            made = edit(raw, serial, args.value, args.follow)
            found = verify(raw, made, serial, args.value, args.follow)
            if not found['ok']:
                cli.error('the edit did not pass its verification: '+json.dumps(found['checks']))
            with open(args.output, 'xb') as out:
                out.write(made)
            print(json.dumps(found, indent=1))
        else:
            print(json.dumps(survey(args.folder, args.count, args.limit), indent=1))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
