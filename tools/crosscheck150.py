"""H-150. Project pending markers for the Session 2 designs, without writing CAD.

The default report uses shipped synthetic inputs only. --returns also
compares local CATIA saves. Only case names and counts leave this module's CLI.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import re
from pathlib import Path
from struct import pack
from zipfile import BadZipFile, ZipFile

from catre.foundation import compact
from catre.graph import compact_at, decode, word
from catre.scope import need
from catre.synchro import STALE, SYNCED, State, flag_at, ordinary, parts
from tools import harvest130, returned, session2
from tools.k24 import product_node
from tools.key80 import constraint_mode
from tools.saved122 import containers, frame, layout
from tools.solver77 import vector
from tools.spread114 import FormulaInput, field


class Source(State):
    """One local copy of the input graph. No serials taken from an edited part."""

    def __init__(self, raw):
        streams = containers(raw)
        spec = streams['CATPrtCont']
        need(spec[83:88] == b'V5R21', 'release')
        book = layout(spec)
        rows = {r.serial: r for r in book['rows']}
        need(len(rows) == len(book['rows']), 'duplicate object')
        self.words = book['words']
        super().__init__(spec, rows, self.words)
        self.product = streams['CATProdCont']
        self.product_at = flag_at(product_node(self.product)[0])
        for fs in self.fields.values():
            need(len(fs) == len({f.name for f in fs}), 'duplicate field')

    def one(self, kind, members=None):
        i, = (i for i in (self.links if members is None else members) if self.rows[i].kind == kind)
        return i

    def node(self, i):
        row = self.rows[i]
        n = decode(self.data, row.offset, row.end, self.words)
        need(n and (n.kind, n.role) == (row.kind, row.role), 'object identity')
        return n

    def constraint(self, role, members=None, axis=None):
        matches = []
        for i in self.links if members is None else members:
            if self.rows[i].kind != 'ConstraintDYS':
                continue
            link = self.links[i]
            if not link.get('values'):
                continue
            value, = link['values']
            if self.rows[value].role != role:
                continue
            if axis and self.rows[link['elts'][0]].kind != '2DAxis_'+axis+'Direction':
                continue
            need(self.rows[value].kind == 'LENGTH' and
                 constraint_mode(self.data, self.rows[i], self.words) == 1, 'driving constraint')
            matches.append(value)
        driver, = matches
        return driver

    def harvest(self, case):
        """Translate H-130's edit instructions into typed paths on the built part."""
        need(case in harvest130.BY_KEY, 'unknown harvest request')
        if case in ('pad_len', 'pad_second', 'pad_sym', 'twin_pad', 'mirror'):
            pad = self.one('Pad')
            limit = 'StartLimit' if case == 'pad_second' else 'EndLimit'
            return self.links[self.links[pad][limit]]['Length']
        if case in ('boolean_add', 'boolean_remove'):
            op = self.one('Add' if case == 'boolean_add' else 'Remove')
            tool, = self.links[op]['ToolList']
            need(self.rows[tool].kind == 'HybridBody', 'tool body')
            pad = self.one('Pad', self.links[tool]['_FtrList'])
            return self.links[self.links[pad]['EndLimit']]['Length']
        if case in ('pocket_depth', 'pocket_through'):
            limit = self.links[self.one('Pocket')]['EndLimit']
            return self.links[limit]['Type' if case == 'pocket_through' else 'Length']
        if case in ('circle_radius', 'plate_big', 'sketch_cst'):
            return self.constraint('Length' if case == 'sketch_cst' else 'Radius')
        if case.startswith('hole_'):
            hole = self.links[self.one('Hole')]
            if case in ('hole_cbore', 'hole_csink', 'hole_cdrill'):
                return self.links[hole['TypeObject']]['Depth']
            if case == 'hole_depth':
                return self.links[hole['StartLimit']]['Length']
            if case in ('hole_blind', 'hole_v', 'hole_taper', 'hole_through'):
                return hole['Diameter']
            return hole[{'hole_moved': 'Sketch', 'hole_thread': 'ThreadDepth'}[case]]
        if case == 'formula':
            members = self.links[self.one('ParameterSet')]['Components']
            i, = (j for j in members if self.rows[j].kind == 'LENGTH' and self.rows[j].role == 'Height')
            return i
        owner, name = {'shaft': ('Shaft', 'EndAngle'), 'pattern_rect': ('RectPattern', 'Nb1'),
                       'fillet': ('CstEdgeRibbon', 'Radius'), 'chamfer': ('ChamferRibbon', 'Length1'),
                       'shell': ('Shell', 'IntOffset')}[case]
        return self.links[self.one(owner)][name]

    def generated(self, access):
        """H-144 access request only. Its length_records were derived from the edited side."""
        roster = self.links[self.one('MechanicalTool')]['_FtrList']
        op, = (i for i in roster if self.rows[i].kind in ('Pad', 'Hole', 'Pocket')
               and self.node(i).alias == access['feature'])
        refs = self.links[op]
        if access['kind'] == 'feature_length':
            path = {'FirstLimit.Dimension': ('EndLimit', 'Length'),
                    'BottomLimit.Dimension': ('StartLimit', 'Length'),
                    'Diameter': ('Diameter',), 'ThreadDepth': ('ThreadDepth',),
                    'HeadDepth': ('TypeObject', 'Depth'),
                    'HeadDiameter': ('TypeObject', 'Diameter')}[access['member']]
            driver = op
            for key in path:
                driver = self.links[driver][key]
        else:
            if self.rows[op].kind == 'Hole':
                sketch = refs['Sketch']
            else:
                sketch, = self.links[refs['Profile']]['ProfileList']
            members = self.links[sketch]['_FtrList']
            if access['kind'] == 'axis_distance':
                need(access['axis'] in ('H', 'V'), 'axis')
                driver = self.constraint('Offset', members, access['axis'])
            else:
                need(access['kind'] == 'sketch_radius', 'selector')
                driver = self.constraint('Radius', members)
        n = self.node(driver)
        need(n.kind == 'LENGTH' and n.value == access['from_mm'], 'source dimension')
        return driver

    def relation(self, driver, kind):
        """H-114, bounded to one explicit input and one reciprocal result."""
        rel, = (i for i in self.fields if self.rows[i].kind == kind and not self.stale(i))
        raw = self.rows[rel].data
        key, pos = word(raw, 0, self.words)
        args, pos = vector(raw, pos, tagged=True)
        f = field(self, rel, 'paramin')
        need(key == 'paramin' and args == [(driver, self.node(driver).ident)] and
             (f.type, f.marker, f.empty, f.operand) == (11, 0xf4, False, args[0][1]), 'relation input')
        key, pos = word(raw, pos, self.words)
        active, pos = compact_at(raw, pos)
        need(key == 'active' and self.rows[active].kind == 'Boolean', 'relation switch')
        if kind == 'RelationExpFct':
            key, pos = word(raw, pos, self.words)
            expr, pos = compact_at(raw, pos)
            need(key == 'expression' and self.rows[expr].kind == 'Formula', 'expression')
        key, pos = word(raw, pos, self.words)
        children, pos = vector(raw, pos)
        need(key == 'Components' and children == [(active, 0)], 'relation children')
        key, pos = word(raw, pos, self.words)
        result, pos = vector(raw, pos, tagged=True)
        (out, sep), = result
        need(key == 'paramout' and pos == len(raw) and sep == 0 and out != driver and
             self.rows[out].kind == 'LENGTH' and self.links[out]['Valby'] == rel and
             field(self, rel, 'paramout').marker == 0xe8, 'relation result')
        self.links[rel] = dict(paramin=[driver], paramout=[out])
        self.fields[rel] = [FormulaInput(**vars(x)) if x is f else x for x in self.fields[rel]]


@dataclass(frozen=True)
class Plan:
    """Source offsets are local to the two containers and should never be copied to another save."""
    fields: dict
    headers: set
    move: tuple | None

    def signature(self):
        return ({key: (f.marker, f.type, f.empty) for key, f in self.fields.items()}, self.headers)

    def project(self, source):
        """Rebuild isolated 7C07 contents. Never splice a resized body into a file."""
        need(self.headers <= source.fields.keys() and
             all(i in source.fields and field(source, i, name) == f for (i, name), f in self.fields.items()),
             'projection does not belong to source')
        projected = {}
        for i, fs in source.fields.items():
            row = source.rows[i]
            _, start, stop = parts(source.data, row)
            body = bytearray(source.data[start:stop])
            flag = source.data[flag_at(row)]
            if i in self.headers:
                need(not flag & STALE, 'already stale')
                flag |= STALE
            # Work backwards so a size change never invalidates the next offset.
            for f in reversed(fs):
                at = f.offset-start
                if (i, f.name) in self.fields:
                    need(body[at] == f.marker and f.marker & SYNCED,
                         'unexpected field')
                    if f.empty:
                        companion(body, at, f)
                    else:
                        body[at] &= ~SYNCED
                if self.move and i == self.move[0] and f.name == 'DataBloc':
                    origin(body, at, f, self.move[1:])
            projected[i, row.kind, row.role] = flag, bytes(body)
        product = source.product[source.product_at]
        need(not product & STALE, 'stale product')
        return projected, product | STALE


def companion(body, at, f):
    """Two bounded empty-field transitions. Preserve the final frame separator."""
    old = compact(f.operand) + bytes.fromhex('e9 d4 17 04 37')
    start = at-len(compact(f.operand))-1
    need(start >= 0 and body[start:at+5] == old+b'\xfe', 'empty descriptor')
    if f.name == 'Activity':
        new = compact(f.operand+2) + bytes.fromhex('e8 c4 17 37')
        need(len(old) == 7 and len(new) == 6, 'activity width')
    else:
        need(f.name == 'Init' and f.operand == 0, 'limit initialization')
        new = compact(1) + bytes.fromhex('e9 c4 17 04 37')
    body[start:at+4] = new


def origin(body, at, f, xy):
    """A single unconstrained sketch point moving from local (0,0)."""
    tag = bytes.fromhex('e8 e4 07 37 83 81')
    old = compact(f.operand) + tag + b'\xe8\xe8'
    new = compact(f.operand+1) + tag + b''.join(b'\xe6'+pack('<d', v) for v in xy)
    need(at >= 3 and len(old) == 10 and len(new) == 26 and
         body[at-3:at+8] == old+b'\xfe', 'point descriptor')
    body[at-3:at+7] = new


def plan(source, case):
    if case in harvest130.BY_KEY:
        driver = source.harvest(case)
        if case in ('pad_sym', 'formula'):
            source.relation(driver, 'RelationSymetric' if case == 'pad_sym' else 'RelationExpFct')
    else:
        driver = source.generated(session2.PAIRS[case]['access'])
    markers, stale, _ = source.spread(driver)
    need(markers and stale, 'no propagation')
    move = None
    if case == 'hole_moved':
        # SetOrigin edits the point of the positioning sketch directly.
        need(source.rows[driver].kind == 'PRTSketch', 'hole sketch')
        point = source.one('2DPoint', source.links[driver]['_FtrList'])
        field(source, point, 'DataBloc')
        edit, = harvest130.BY_KEY[case].edit
        request = re.fullmatch(r'Hole\.SetOrigin ([-0-9.]+), ([-0-9.]+), 0\.0', edit)
        need(request, 'origin request')
        move = (point, *map(float, request.groups()))
        stale.add(driver)
    extras = {('ConstraintDYS', 'values'): 'Activity', ('Limit', 'Type'): 'Init'}
    for i, name in list(markers):
        other = extras.get((source.rows[i].kind, name))
        if other:
            f = field(source, i, other)
            if f.empty:
                need(f.type == 0x17 and f.marker == 0xd4 and other not in source.links[i],
                     'unsupported companion field')
                markers[i, other] = f
    return Plan(markers, stale, move)


def read_bodies(spec, words=None):
    """H-122 frame bounds, independent of the traversal and its field decoder."""
    book = layout(spec)
    need(words is None or words == book['words'], 'dictionary changed')
    rows = {}
    seen = set()
    for row in book['rows']:
        need(row.serial not in seen, 'duplicate serial')
        seen.add(row.serial)
        if not ordinary(spec, row) or row.kind == 'CATCatalogManager':
            continue
        start, stop = frame(spec, row)
        need(start <= stop <= row.end, 'attribute frame')
        rows[row.serial, row.kind, row.role] = spec[row.offset+14], spec[start:stop]
    return rows


def observed(source):
    return read_bodies(source.data), source.product[source.product_at]


def length_suffixes(source, access):
    """H-144 only. Patch the sole driver in isolated suffixes, including opaque siblings in the check."""
    driver = source.generated(access)
    result = {}
    for i, row in source.rows.items():
        if row.kind != 'LENGTH':
            continue
        start = parts(source.data, row)[2]
        suffix = source.data[start:row.end]
        if i == driver:
            pos = source.node(i).payload-start
            need(0 < pos and suffix[pos-1:pos+8] == b'\xe6'+pack('<d', access['from_mm']),
                 'length encoding')
            suffix = suffix[:pos]+pack('<d', access['to_mm'])+suffix[pos+8:]
        result[i, row.role] = suffix
    return result


def compare_lengths(expected, spec):
    """Read candidate suffixes independently of the source offsets or the candidate writer."""
    rows = [r for r in layout(spec)['rows'] if r.kind == 'LENGTH']
    actual = {(r.serial, r.role): spec[frame(spec, r)[1]:r.end] for r in rows}
    need(len(actual) == len(rows) and actual.keys() == expected.keys(), 'different length roster')
    return sum(actual[k] != expected[k] for k in expected)


def check_streams(raw, case, spec, product=None):
    """Check proposed payloads. LENGTH suffixes only for H-144. No ID or clock validation."""
    source = Source(raw)
    expected, flag = plan(source, case).project(source)
    actual = read_bodies(spec, source.words)
    need(expected.keys() == actual.keys(), 'different ordinary objects')
    suffixes = None
    if case in session2.PAIRS:
        suffixes = compare_lengths(length_suffixes(source, session2.PAIRS[case]['access']), spec)
    return dict(length_mismatches=suffixes,
                body_mismatches=sum(expected[k][1] != actual[k][1] for k in expected),
                header_mismatches=sum(expected[k][0] != actual[k][0] for k in expected),
                product_matches=None if product is None else product[flag_at(product_node(product)[0])] == flag)


def restored(before, after, prediction):
    """Check only the predicted marker positions after Update. Operands may have advanced."""
    for i in prediction.headers:
        a, b = before.rows[i], after.rows[i]
        if (a.kind, a.role, before.data[flag_at(a)]) != (b.kind, b.role, after.data[flag_at(b)]):
            return False
    for (i, name), old in prediction.fields.items():
        new = field(after, i, name)
        if (new.marker, new.type) != (old.marker, old.type):
            return False
    return before.product[before.product_at] == after.product[after.product_at]


def local(folder, key, stage):
    raw = returned.read(folder/session2.saved(key, stage), session2.LIMIT)
    need(isinstance(raw, bytes), 'local save required')
    return Source(raw)


def compare(folder, case, original=None):
    """Finish predicting before reading pending. A missing post-edit save is never a pass."""
    if original is None:
        key = 'h_'+case
        source = local(folder, key, 'built')
        prediction = plan(source, case)
        suffixes = None
        update = 'updated'
    else:
        key = 'n_'+case.lower()
        shipped = plan(original, case)
        source = local(folder, key, 'opened')
        prediction = plan(source, case)
        need(shipped.signature() == prediction.signature(), 'changed projection after opening')
        suffixes = length_suffixes(source, session2.PAIRS[case]['access'])
        update = 'edited'
    expected = prediction.project(source)
    saved = local(folder, key, 'pending')
    need(saved.words == source.words, 'dictionary changed')
    pending = observed(saved)
    before = observed(source)
    # E29 stopped before the edited save. It contributes no reset evidence.
    reset = None if case == 'E29' else restored(source, local(folder, key, update), prediction)
    return dict(bodies=len(before[0]), fields=len(prediction.fields), flags=len(prediction.headers),
                pending_match=expected == pending, unchanged_match=before == pending,
                length_mismatches=None if suffixes is None else compare_lengths(suffixes, saved.data),
                markers_reset=reset)


def report(folder=None):
    out = dict(hypothesis='H-150', native_edit_verified=False)
    generated = {}
    bundle = (session2.SHIPPED/session2.BUNDLE).read_bytes()
    record = json.loads((session2.ROOT/'state/h145.json').read_text(encoding='utf8'))
    need(sha256(bundle).hexdigest() == record['archive']['sha256'], 'shipped session archive')
    with ZipFile(BytesIO(bundle)) as archive:
        originals = {}
        for case, request in session2.PAIRS.items():
            meta = request['original']
            data = archive.read(meta['file'])
            need(sha256(data).hexdigest() == meta['sha256'], 'shipped original')
            source = originals[case] = Source(data)
            prediction = plan(source, case)
            prediction.project(source)
            # The length_records of a regenerated part can include through depths.
            # Only use them as a competing prediction, after resolving the driver.
            driver = source.generated(request['access'])
            need(str(driver) in request['length_records'], 'missing rebuilt driver')
            generated[case] = dict(fields=len(prediction.fields), flags=len(prediction.headers),
                                   driving_length=driver, extra_rebuilt_lengths=len(request['length_records'])-1)
        # The two H-129 controls have distinct identities. Compare isolated blocks
        # on A7 with the E01 prediction, leaving the number itself out of scope.
        a7 = Source(archive.read('A7_number_only.CATPart'))
        a6 = Source(archive.read('A6_pending.CATPart'))
        e01 = plan(originals['E01'], 'E01')
        out['radius_control'] = dict(projected_match=e01.project(a7) == observed(a6),
                                     number_only_match=observed(a7) == observed(a6))
        # Same counterbore, head diameter vs depth. Test both on the same bytes.
        head = originals['E11']
        diameter, depth = (plan(head, case) for case in ('E11', 'E12'))
        out['counterbore'] = dict(same_headers=diameter.headers == depth.headers,
                                  same_count=len(diameter.fields) == len(depth.fields),
                                  differing_fields=sorted(name for _, name in
                                                          diameter.fields.keys() ^ depth.fields.keys()))
    out['generated'] = generated
    if folder is not None:
        need(folder.is_dir() and not folder.is_symlink(), 'local directory')
        out['harvest'] = {key: compare(folder, key) for key in harvest130.BY_KEY}
        out['pairs'] = {key: compare(folder, key, source) for key, source in originals.items()}
    return out


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--returns', type=Path, help='optional authorized local Session 2 folder')
    args = cli.parse_args(argv)
    try:
        result = report(args.returns)
    except (*returned.ERRORS, OSError, BadZipFile):
        print(json.dumps({'status': 'incomplete or unsupported input'}))
        return 2
    print(json.dumps(result, indent=2))
    if (not result['radius_control']['projected_match'] or result['radius_control']['number_only_match']
            or not result['counterbore']['same_headers'] or not result['counterbore']['same_count']
            or result['counterbore']['differing_fields'] != ['Depth', 'Diameter']):
        return 1
    for group in ('harvest', 'pairs'):
        for row in result.get(group, {}).values():
            if (not row['pending_match'] or row['unchanged_match'] or row['markers_reset'] is False
                    or row['length_mismatches'] not in (0, None)):
                return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
