"""H-205. Compare the published R21 harvest report with its saved byte counts."""
import json
from pathlib import Path

from tools import harvest130, pending149, records165, session2
from tools.twin96 import need, number

ROOT = Path(__file__).resolve().parents[1]
SESSION = ROOT / 'state/native/2026-12-29-r21sp0-session2'
STATES = ('built', 'pending', 'updated', 'reopened')
VOLUME_MM3 = 0.1
CENTRE_MM = 1e-6


def checkpoint(obs, key):
    """Report only active, uniquely named MainBody shapes and complete moments."""
    need(obs.get(key+'.saved') == 'done', 'missing save')
    n = int(obs[key+'.shapes'])
    shapes = {}
    for i in range(1, n+1):
        prefix = f'{key}.shape{i}'
        name = obs[prefix+'.name']
        need(name and name != 'unreadable' and name not in shapes, 'ambiguous shape')
        need(obs.get(prefix+'.inactive') == 'false', 'inactive or unreadable shape')
        status = obs.get(prefix+'.up_to_date')
        need(status in ('true', 'false'), 'unknown shape status')
        shapes[name] = status == 'true'
    volume, centre = session2.solid(obs, key)
    need(shapes and volume is not None and volume > 0 and centre is not None,
         'missing shape or measurement')
    return shapes, (volume, *centre)


def difference(before, after):
    """Classify the observable difference, giving volume priority."""
    if abs(before[0]-after[0]) > VOLUME_MM3:
        return 'volume'
    if any(abs(a-b) > CENTRE_MM for a, b in zip(before[1:], after[1:])):
        return 'centroid_only'
    return 'indistinguishable'


def trace(obs, specimen, marks, file_case):
    prefix = 'h_'+specimen+'.'
    need(obs.get(prefix+'end') == 'complete', 'incomplete case')
    shapes, moments = [], []
    for action, state in zip(('make', 'edit', 'update', 'reopen'), STATES):
        need(obs.get(prefix+action) == 'done', 'missing action')
        seen, measured = checkpoint(obs, prefix+state)
        shapes.append(seen)
        moments.append(measured)
    built, pending, updated, reopened = shapes
    need(all(s.keys() == built.keys() for s in shapes), 'different shapes')
    need(all(built.values()), 'not current at start')
    stale = sorted(name for name, current in pending.items() if not current)
    width, next_width = marks['specification_bytes']
    outputs = None
    headers = file_case['flags']['observed']
    if width == next_width:
        flips = marks['flips']
        outputs = flips.get('d8>c8', 0)
        need(flips.get('00>04', 0)+flips.get('08>0c', 0) == headers, 'header counts')
        refs = sum(flips.get(k, 0) for k in ('d4>c4', 'f4>e4', 'd8>c8'))
        need(refs == file_case['markers']['observed'], 'marker counts')
    return dict(pending_stale=stale, d8_to_c8=outputs, header_flags=headers,
                updated_current=all(updated.values()), reopened_current=all(reopened.values()),
                built_to_pending=difference(*moments[:2]),
                pending_to_updated=difference(*moments[1:3]),
                updated_to_reopened=difference(*moments[2:]))


def readings(obs, specimen, suffix):
    out = []
    for state in ('built', 'reopened'):
        values = [value for name, value in session2.listed(obs, f'h_{specimen}.{state}')
                  if name.endswith(suffix)]
        need(len(values) == 1 and values[0] not in ('unreadable', '', None), 'parameter')
        out.append(values[0])
    return out


def displacement(obs):
    """Infer removed volume motion from first moments for H-130's blind Hole."""
    before, after = [session2.solid(obs, 'h_hole_moved.'+s) for s in ('pending', 'updated')]
    volume, start = before
    total, end = after
    need(None not in (volume, total, start, end), 'missing Hole observation')
    need(0 < volume < harvest130.BLOCK and abs(total-volume) <= VOLUME_MM3, 'volume')
    return [round((a-b)*volume/(harvest130.BLOCK-volume), 8) for a, b in zip(start, end)]


def result_markers(raw):
    """Absolute byte positions for typed ResultOUT references of a shipped plate."""
    part = pending149.Part(raw)
    out = {}
    for i, row in part.rows.items():
        if i not in part.state.fields:
            continue
        for ref in records165.references(part.spec, row, part.words):
            if ref.name == 'ResultOUT':
                need(row.kind not in out, 'ambiguous plate output')
                out[row.kind] = dict(offset=part.spec_at+ref.offset, marker=f'{ref.marker:02x}')
    need(out.keys() == {'MechanicalTool', 'Pad', 'Pocket'}, 'missing plate output')
    return out


def plates(obs):
    """Synthetic A6 and A7 inputs, each paired with its actual Session 2 observations."""
    out = {}
    for case, filename in (('pending', 'A6_pending'), ('number', 'A7_number_only')):
        raw = (ROOT / 'examples/ablate' / (filename+'.CATPart')).read_bytes()
        prefix = 'a_'+case+'.'
        case_data = dict(outputs=result_markers(raw))
        for action, state in (('open', 'opened'), ('update', 'updated')):
            key = prefix+state+'.'
            need(obs.get(prefix+action) == obs.get(key+'saved') == 'done', 'plate step')
            flags = {s: obs[key+s+'_up_to_date'] for s in ('pad', 'pocket', 'sketch')}
            need(all(v in ('true', 'false') for v in flags.values()), 'plate status')
            dim, radius = number(obs.get(key+'dimension')), number(obs.get(key+'circle_radius'))
            need(None not in (dim, radius), 'plate dimensions')
            case_data[state] = dict(stale=[s for s, v in flags.items() if v == 'false'],
                                    dimension_mm=dim, radius_mm=radius)
        out[filename] = case_data
    return out


def measure():
    obs = session2.parse_report((SESSION / 'session2_report.txt').read_text(encoding='ascii'))
    marks = json.loads((SESSION / 'pending_marks.json').read_text(encoding='ascii'))
    cases = json.loads((ROOT / 'state/h149.json').read_text(encoding='ascii'))['native_harvest']['cases']
    need(marks.keys() == cases.keys() == harvest130.BY_KEY.keys(), 'different cohorts')
    rows = {k: trace(obs, k, marks[k], cases[k]) for k in sorted(marks)}
    fixed = {k: r for k, r in rows.items() if r['d8_to_c8'] is not None}
    misses = [k for k, r in fixed.items() if r['d8_to_c8'] != len(r['pending_stale'])]
    controls = {
        'boolean_add': r'\Body_Tool\Pad_Tool\FirstLimit\Length',
        'boolean_remove': r'\Body_Tool\Pad_Tool\FirstLimit\Length',
        'pattern_rect': r'\Pattern_Test\NumberInDir1',
        'hole_thread': r'\Hole_Test\Tap depth',
    }
    return dict(hypothesis='H-205', status='negative' if misses else 'candidate',
                source='Session 2 R21 SP0 harvest, published report, derived counts and ablation controls',
                new_catia_run=False, fixed_width=len(fixed), output_count_exceptions=misses,
                header_count_matches=sum(r['header_flags'] == len(r['pending_stale'])
                                         for r in fixed.values()),
                built_and_reopened={k: readings(obs, k, path) for k, path in controls.items()},
                inferred_hole_translation_mm=displacement(obs), ablation=plates(obs), cases=rows)


if __name__ == '__main__':
    print(json.dumps(measure(), indent=1))
