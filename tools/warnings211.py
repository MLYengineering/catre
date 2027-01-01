"""Predict H-169 input gaps and compare with an in-memory readback, without changing policy."""
import argparse
from collections import Counter
import json
from pathlib import Path

from catre.synchro import SYNCED, INPUT
from tools import audit165, complete169, dev209, pending149, records165

ROOT = Path(__file__).resolve().parents[1]
Part = pending149.Part


def inputs(part):
    for i, fields in part.state.fields.items():
        for f in fields:
            if not f.empty and f.type in pending149.REFERENCES and f.marker & INPUT:
                yield i, f


def candidates(part):
    """Where the plan and an identifier-only lookup disagree before any change."""
    for i, f in inputs(part):
        if not f.marker & SYNCED:
            continue
        hits = complete169.by_identifier(part, i, f)
        if not hits or hits & part.target(i, f):
            continue
        other, = hits
        direct = part.state.links[i].get(f.name)
        if i in part.state.opaque:
            reason = 'opaque'
        elif direct is None:
            reason = 'absent'
        elif direct == 0 and part.rows[i].kind == 'SolveManager' and f.name in (
                'ImportedGeometries', 'Constraints'):
            reason = 'zero_count'
        elif isinstance(direct, int) and part.ids.get(direct) == 0:
            reason = 'direct_zero_id'
        else:
            reason = 'other'
        yield i, f, other, reason


def predict(part, driver, possible):
    cleared, stale = pending149.plan(part, {driver})
    return {f.offset: (i, f, j, cause) for i, f, j, cause in possible
            if j in stale and (i, f.name) not in cleared}


def observed(part):
    """Input markers pointing by unique identifier at rows with an open input."""
    opened = {i for i, f in inputs(part) if not f.marker & SYNCED}
    return {f.offset for i, f in inputs(part) if f.marker & SYNCED
            and opened & complete169.by_identifier(part, i, f)}


def measure(raw):
    part = Part(raw)
    possible = list(candidates(part))
    before = observed(part)
    totals = Counter(parts=1, initial_gaps=len(before))
    for driver, value, _ in audit165.requests(raw):
        totals['edits'] += 1
        expected = predict(part, driver, possible)
        edited = Part(pending149.apply(raw, {driver: value}))
        after = observed(edited)
        actual = after - before
        totals['exact_sets'] += actual == set(expected)
        totals['missing'] += len(actual - expected.keys())
        totals['extra'] += len(expected.keys() - actual)
        totals['removed'] += len(before - after)
        totals['new_markers'] += len(actual)
        totals['edits_with_new_markers'] += bool(actual)
        totals['links_with_gaps'] += complete169.left(complete169.gaps(
            edited, complete169.by_links))[0] > complete169.left(complete169.gaps(
                part, complete169.by_links))[0]
        if expected:
            totals['predicted'] += 1
            causes = set()
            for at, (i, f, j, cause) in expected.items():
                causes.add(cause)
                totals['markers.'+cause] += 1
                totals['earlier_hit.'+cause] += j < i
                direct = part.state.links[i].get(f.name)
                if cause == 'direct_zero_id':
                    totals['same_role'] += part.rows[direct].role == part.rows[j].role
                    totals['direct_still_current'] += not edited.state.stale(direct)
                confirmations = records165.references(edited.spec, edited.rows[i], edited.words)
                totals['backward_confirmed'] += any(
                    x.offset == at and x.marker == f.marker and x.operand == f.operand
                    and x.name == f.name for x in confirmations)
            totals['edits.'+'+'.join(sorted(causes))] += 1
    totals['affected_parts'] = int(bool(totals['edits_with_new_markers']))
    return totals


def controls():
    raw = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
    out = {}
    for key in ('A6_pending', 'A7_number_only'):
        other = (ROOT/'examples/ablate'/(key+'.CATPart')).read_bytes()
        diff = pending149.observe(raw, other)
        part = Part(other)
        driver, = diff['content']
        marks, stale = pending149.plan(Part(raw), {driver})
        out[key] = dict(pending=part.pending, markers=len(diff['markers']), flags=len(diff['flags']),
                        plan_matches=diff['markers'] == marks.keys() and diff['flags'] == stale,
                        id_gaps=len(observed(part)), changed_value=part.value(driver) != Part(raw).value(driver))
    return out


def survey(group, original):
    hashes = sorted(original['survey']['sha256_of_the_originals_with_a_verified_edit'])
    if len(set(hashes)) != len(hashes) or not set(hashes) <= group.keys():
        raise ValueError('incomplete original set')
    counts = dict(first=Counter(), remaining=Counter())
    for rank, h in enumerate(hashes):
        counts['first' if rank < 60 else 'remaining'].update(measure(dev209.read(group[h])))
    return dict(hypothesis='H-211', catia_tested=False, digest_set=dev209.fingerprint(hashes),
                controls=controls(), **counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'initial', 'original'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    group, = dev209.selection(args.manifest, args.initial)
    print(json.dumps(survey(group, json.loads(args.original.read_text())), indent=2, sort_keys=True))
