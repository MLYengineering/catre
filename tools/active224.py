"""H-224: features of a part switched off and on in the file itself, as CATIA's Deactivate does.

    switches(raw)           [{serial, name, kind, on}] of the features that have such a switch
    switched(raw, {n: on})  the same part with those set. All else stays, but for the marks that ask CATIA for an Update

CATIA changes two bytes: `NewActivity` from 1 to 0 and the number in front of it, which counts how often the feature was switched. It starts
at 1020 and rises by one each time, also when the feature is switched on again: between two saves of one design by an odd number in 927 of
927 switched features (Corpus, 1 January 2027). A4 and A5 of the ablation were made that
way. CATIA V5R21 read their features as inactive, and built them when they were switched on (docs/NATIVE-RUN-2.md). Those two
hold no mark. Here the feature and what stands on it are marked as after an edit of its dimensions (H-149), so that a plain Update
builds the part. That combination has not been seen by CATIA.
"""
from tools.graft172 import STALE, Refused, compact, demand, mark


def _open(raw):
    from catre import studio
    return studio._opened(bytes(raw))


def _switch(doc, s):
    """The field that says whether a feature is on, or None. Planes and solids have it unset."""
    f = next((f for f in doc.objects[s]['fields'] if f['name'] == 'NewActivity'), None)
    return f if f and f['mode'] is None and f['value'] in (0, 1) and len(f['places']) == 1 else None


def switches(raw):
    doc = _open(raw)
    return [dict(serial=s, name=doc.called(s), kind=o['kind'], on=_switch(doc, s)['value'] == 1) for s, o in doc.objects.items()
            if _switch(doc, s) and any(f['name'] == 'ResultOUT' for f in o['fields'])]


def switched(raw, wanted, marked=True):
    """marked=False gives the two bytes of CATIA alone."""
    doc, known = _open(raw), {f['serial']: f for f in switches(raw)}
    demand(wanted and all(s in known for s in wanted), 'this feature has no switch')
    todo = {s: on for s, on in wanted.items() if known[s]['on'] != bool(on)}
    demand(todo, 'every feature is as it is wanted already')
    from tools import pending149
    part, out = pending149.Part(bytes(raw)), bytearray(raw)
    base = part.spec_at
    for s, on in todo.items():
        f = _switch(doc, s)
        number = next(t for t in doc.rows[doc.index[s]][2] if t.kind == 'ident' and f['at'] < t.start < f['marker_at'])
        for a, b, v in ((number.start, number.end, f['operand']+1), (f['places'][0], f['places'][0]+1, int(bool(on)))):
            new = compact(v, b-a)
            demand(len(new) == b-a, 'the switch does not fit in its place')
            out[base+a:base+b] = new
    if not marked:
        return bytes(out)
    own = set(todo) | {q for s in todo for q in _below(doc, s) if 'value_at' in doc.objects[q]}
    made = bytes(mark(bytes(out), own)[0])
    # A part that waits for an Update already has those marks, and gets no second ones.
    after = _open(made)
    demand(len(made) == len(raw) and all(after.objects[s]['flag'] & STALE for s in todo), 'the feature would not be built anew')
    return made


def _below(doc, s):
    """What a feature owns, without the sketches of it, which do not change."""
    out, todo = [], [s]
    while todo:
        for q in doc.kids.get(todo.pop(), ()):
            if doc.objects[q]['kind'] != 'PRTSketch':
                out.append(q)
                todo.append(q)
    return out
