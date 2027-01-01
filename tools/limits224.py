"""H-224: Pads, Pockets and Holes that end at geometry and not at a number, in the CATPart writer.

What the rows hold is H-194: the type of the limit, no driving row for its length, `OffsetFromSurface` 0 mm, and for a plane
or face what `Init` leads to. Type 2 is the next face for a Pad, 6 for a Pocket or Hole, 3 the last face, 4 a plane or flat face.
Without them a Pocket through a plate was written with the thickness the plate had, and did not follow it.

No CATIA has opened such a part.
"""
from tools.native212 import LINK, LIST, SYNCED, demand

NEXT, LAST, PLANE = dict(pad=2, pocket=6, hole=6), 3, 4


def sides(op):
    """{side: type} of a pad or pocket, side is `from` or `to`."""
    from catre.studio import LIMIT
    out = {k: PLANE for k in op.get('upto', ())}
    if op.get('next') and op['kind'] != 'hole':
        out[op['next']] = NEXT[op['kind']]
    if op.get('through'):
        out.update({k: LAST for k in ('from', 'to') if abs(op[k]) >= LIMIT and k not in out})
    return out


def numbers(op):
    """The operation with lengths in place of such limits, as the older writers take it. In CATIA the number has no effect there."""
    if op['kind'] not in ('pad', 'pocket') or not sides(op):
        return op
    new = {k: v for k, v in op.items() if k not in ('through', 'next')}
    far = [k for k, mode in sides(op).items() if mode != PLANE]
    if 'to' in far:
        new['to'] = (0.0 if 'from' in far else op['from'])+20.0
    if 'from' in far:
        new['from'] = new['to']-(40.0 if 'to' in far else 20.0)
    return new


def write(rows, op, made):
    """The limits of a feature that stands in the rows with lengths."""
    s = rows.find(op['name'])
    if op['kind'] == 'hole':
        if op.get('next'):
            kind = rows.link(rows.link(s, 'StartLimit'), 'Type')
            demand(rows.rows[kind]['parameter']['value'] == LAST, 'a hole up to next is written first as one up to last')
            rows.rows[kind]['parameter']['value'] = NEXT['hole']
        return
    for side, mode in sides(op).items():
        limit = rows.link(s, 'EndLimit' if side == 'to' else 'StartLimit')
        kind, length = rows.link(limit, 'Type'), rows.link(limit, 'Length')
        if not rows.ident(kind):
            rows.rows[kind].update(ident=rows.number(), changed=rows.now)
        rows.rows[kind]['parameter'].update(value=mode, number=1)
        gone = [q for q, o in rows.rows.items() if o['kind'] == 'MFparameter' and rows.link(q, 'MAvalue') == length]
        listed = [q for q in rows.link(s, '_FtrList') if q not in gone]
        for q in gone:
            del rows.rows[q]
        offset = rows.link(limit, 'OffsetFromSurface')
        if offset is None:
            offset = rows.size('LENGTH', limit, 'OffsetFromSurface', 0, False)
            rows.put(limit, 'OffsetFromSurface', LINK, 0xc4, '', 'link E8', ('to', offset))
            rows.put(limit, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', q) for q in rows.link(limit, '_FtrList')+[offset]])
        if mode == PLANE:
            at = op['upto'][side]
            if 'face' in at:
                from tools import native212
                to = native212._named(rows, 'limit', s, [at['face']], None)[0]
                listed.append(to)
            else:
                to = made[at['plane']]
            rows.put(limit, 'Init', LINK, 0xc4, '', 'link E8', ('to', to))
        rows.put(s, '_FtrList', LIST, rows.field(s, '_FtrList')['marker'] & ~SYNCED, '', 'link E8', [('to', q) for q in listed])
