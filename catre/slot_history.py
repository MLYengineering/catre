"""Pad, through drills and an ordered sequence of profiled through Pockets."""
from . import k1, mixed_geometry, rounded_history, section_wire, slot_cgm
from .cgm_check import counted, decode_targets, face_cycles, objects, payload
from .lineage import confirmed
from .scope import need, read_graph


def history(cgm, spec, identity, j):
    sides = sum(f'outer{i}' in j.ids for i in range(8)) or 4

    def append(scope, cell, support, features, previous, faces):
        cuts = [i for i, kind in features.items() if kind == 'Pocket']
        need(1 <= len(cuts) <= 5, 'missing slot profiles')

        def slots(key, prior, retained):
            for i, op in enumerate(cuts, 1):
                prefix = f'slot{i}_'
                need(features[op-10] == 'PRTSketch' and features[op-8] == 'SketchSupport'
                     and features[op+1] == 'Solid', 'slot feature layout')
                sketch = support(key+6, op-8, prefix)
                scope(sketch, op-10, prefix+'sketch', range(sketch+1, sketch+5))
                for edge in range(4):
                    cell(sketch+1+edge, sketch, prefix+'ske'+str(edge), edge+1)
                tool = sketch+5
                scope(tool, op, prefix+'pad', range(tool+1, tool+7), [prior, sketch])
                cell(tool+1, tool, prefix+'face4', 1)
                for edge in range(4):
                    cell(tool+5-edge, tool, prefix+'face'+str(edge), 0, [sketch+edge+1], used=True)
                cell(tool+6, tool, prefix+'face5', 2)
                result = tool+7
                for n, cap in enumerate(('ttrim', 'btrim')):
                    cell(result+1+n, result, prefix+cap, parents=[retained[n]], modified=True,
                         used=i == len(cuts))
                retained = [result+1, result+2, *range(tool+2, tool+6), *retained[2:]]
                name = 'solid' if i == len(cuts) else prefix+'result'
                scope(result, op+1, name, retained, [tool, prior])
                prior, key = result, result+3
            return prior

        drills = {i: k for i, k in features.items() if i < cuts[0]}
        return mixed_geometry._holes(scope, cell, support, drills, previous, faces,
                                     pocket=False, ids=j.ids, profile_edges=sides, then=slots)

    return k1.graph(cgm, spec, identity, j, after_stock=append, profile_edges=sides)


def verify(cgm, spec, graph, plan):
    """Trace each wall to a different sketch edge via the actual bottom rim."""
    chain = confirmed(spec, graph)
    holes, slots = len(plan.bores), len(plan.slots)
    operations = ['Pad'] + ['Hole']*holes + ['Pocket']*slots
    need([step.kind for step in chain] == operations, 'unexpected sequence')
    scopes, cells, _ = read_graph(graph)
    feature = {s.feature: s for s in scopes.values()}
    book = objects(cgm)
    need(len(scopes) == len(feature) == 10+11*holes+7*slots and
         [s.body for s in scopes.values()] == [t for t, (k, _) in book.items() if k == 91],
         'missing, ambiguous or misordered scope')

    def tag(i):
        d = cells[i].details
        need(d[-9:-5] == b'\1\0\4\0' and d[-1] == 0, 'bad history cell target')
        return int.from_bytes(d[-5:-1], 'little')

    def children(t, kind):
        return counted(t, payload(book, t, kind))[0]

    def shell(s):
        target = s.body
        for kind in (91, 101, 96):
            target, = children(target, kind)
        faces = children(target, 97)
        need(len(set(faces)) == len(faces) and sorted(faces) == sorted(map(tag, s.nodes)),
             'shell differs from history')

    stages, sketches = [], []
    for i, step in enumerate(chain):
        sketch, tool, result = (feature[k] for k in (step.sketch, step.operation, step.result))
        shell(tool)
        shell(result)
        sketches.append(sketch.body)
        stages.append(result)
        if i == 0:
            sides = 8 if any(c.radius for c in plan.section) else len(plan.section)
            need(tool.nodes == result.nodes and tool.inputs == (sketch.serial,) and
                 len(sketch.nodes) == sides and len(tool.nodes) == sides+2, 'Pad ancestry')
            need(len(cells) == 29+2*sides+33*holes+24*slots, 'history allocation count')
            if len(plan.section) > 4:
                edges = section_wire.read_wire(book, sketch.body)
                need([e.end for e in edges] == [c.xy for c in plan.section], 'wrong polygon wire')
                rounded_history._pad_parents(book, sketch, result, cells, tag, children, polygon=True)
            continue
        previous = stages[-2]
        need(tool.inputs == (previous.serial, sketch.serial) and
             result.inputs == (tool.serial, previous.serial), 'wrong predecessor')
        for parent, child in zip(previous.nodes[:2], result.nodes[:2], strict=True):
            need(cells[child].parents == (parent,) and
                 children(tag(child), 95)[0] == children(tag(parent), 95)[0], 'cap ancestry')
        if step.kind == 'Hole':
            walls = tool.nodes[2:]
            x, y, radius = rounded_history._drill_walls(book, sketch, tool, cells, tag, children)
            bore = plan.bores[i-1]
            need((x, y) == bore.center and 2*radius == bore.diameter, 'wrong Hole occurrence')
        else:
            slot = plan.slots[i-holes-1]
            edges = slot_cgm.read_edges(book, sketch.body)
            need((edges[3].center, edges[1].center, 2*edges[1].radius) ==
                 (slot.start, slot.end, slot.width), 'wrong slot occurrence')
            root, = children(sketch.body, 91)
            need(children(root, 92) == list(map(tag, sketch.nodes)), 'slot sketch edge order')
            walls = tool.nodes[1:-1]
            (_, rim), = face_cycles(book, tag(tool.nodes[0]))
            parents = {}
            for n, trim in zip(sketch.nodes, rim, strict=True):
                edge = tag(n)
                (_, _, a, b), _ = decode_targets(edge, payload(book, edge, 94), 4)
                need(all(children(k, 6)[1:] == [trim[3]] for k in (a, b)), 'wrong slot carrier')
                parents[trim[0]] = n
            need(len(walls) == len(parents) == 4, 'incomplete slot walls')
            for wall in walls:
                (_, cycle), = face_cycles(book, tag(wall))
                shared, = parents.keys() & {e[0] for e in cycle}
                need(cells[wall].parents == (parents.pop(shared),), 'wrong slot wall parent')
        need(set(result.nodes[2:]) == set(previous.nodes[2:]) | set(walls), 'lost inherited wall')
    need([s.flag for s in stages] == [0]*(len(stages)-1)+[1], 'solid visibility')
    need(int.from_bytes(graph[3:7], 'little') == stages[-1].serial, 'history head is not final result')
    shown = {n for s in scopes.values() if s.flag for n in s.nodes}
    need(all(len(c.details) >= 14 and c.details[-12] == int(n in shown)
             for n, c in cells.items()), 'wrong shown cell')
    return dict(scope_count=len(scopes), cell_count=len(cells), operations=operations,
                result_bodies=[s.body for s in stages], face_counts=[len(s.nodes) for s in stages],
                sketch_bodies=sketches)
