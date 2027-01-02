"""File observations for tools/cad/nested258.mjs. Read the ordered trees before Studio sorts the faces."""
import json
import sys

from catre import studio
from tools import names190, native212, rows172


def observe(plan):
    raw, report = studio.write(plan, 'specification')
    back, notes = studio.read(raw)
    if notes or report['route'] != 'specification':
        raise ValueError(notes or report['route'])
    rows = native212.Rows(raw)
    part = names190.Part.read(raw)
    pad = rows.find('A')
    # A rewrite can start the outline at another corner. Bind by the two points in the file.
    lines = part.elements(part.sketch_of(pad))
    number, = [n for n, s in lines.items() if set(part._points(s)) == {(0, 0), (60, 0)}]
    leaves = {part.side(pad, number): 'side', part.end(pad): 'top'}
    results = {rows.link(rows.find(name), 'ResultOUT'): name for name in ('F', 'G')}

    def face(tree):
        if tree in leaves:
            return leaves[tree]
        kind, owner, key, left, right = tree
        if kind != 'E' or key is not None:
            raise ValueError(tree)
        return f'{results[owner]}({face(left)},{face(right)})'

    pairs = {}
    for name in ('F', 'G', 'H'):
        ribbon, = rows.link(rows.find(name), 'RibbonList')
        pick, = rows.link(ribbon, 'ObjectList')
        edge, = native212._below(rows, pick, 'BrpIRedge')
        pairs[name] = [face(t) for t in part.faces_of(rows.rows[edge]['link']['owner'])]

    # Offsets relative to the CATPrtCont payload, including the field terminator.
    spec = rows172.Spec(rows172.specification(raw))
    second, = rows.link(rows.find('G'), 'RibbonList')
    index = next(i for i, row in enumerate(rows.doc['rows']) if row['serial'] == second)
    fields = spec.row(index)[0]['fields']
    i = next(i for i, f in enumerate(fields) if f['name'] == 'Mode')
    return dict(plan=back, pairs=pairs, side=number, mode=fields[i]['value'], span=[fields[i]['at'], fields[i+1]['at']],
                unruled=report.get('edges_without_a_rule', 0))


if __name__ == '__main__':
    print(json.dumps([observe(p) for p in json.loads(sys.stdin.readline())]))
