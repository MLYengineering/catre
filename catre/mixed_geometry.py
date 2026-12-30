"""Experimental R21 CGM and history for flat blind and through Holes after a Pad or Pocket."""
from dataclasses import replace
from functools import partial

from . import k1, k13
from .bore56 import Blind
from .cgm_pad import Journal
from .construct import Block
from .pocket import Pair, Plate
from .scope import need
from .spec_stream import parse
from .through63 import Through


def _section(j, section, prefix, through):
    """Allocate an independent ZX sketch, keeping references inside this group."""
    wire = Journal()
    k13.section(wire, section, through=through)
    previous = 0
    for row in wire.items:
        j.add(prefix+row.name, row.kind, [prefix+r for r in row.refs], row.data,
              counted=row.counted, flags=row.flags, step=row.tag-previous)
        previous = row.tag


def _prefix(number):
    return 'cut_' if number == 1 else f'cut{number}_'


# Internal CGM names follow physical cut order, independent of the retained
# specification numbers. A new second cut may still be Hole 3 in the editor.
_WIRES = ('', 'second_', 'third_')


def journal(pocket, through, second=None, *more):
    """Build up to three Holes on bare stock or after a centered blind Pocket."""
    if type(pocket) is Block:
        block, cuts = pocket, []
    else:
        need(type(pocket) is Plate and not pocket.through and pocket.x == pocket.y == 0,
             'expected centered blind Pocket')
        block, cuts = pocket.base, [replace(pocket, x=0., y=0.)]
    sections = {}
    holes = (through,) if second is None and not more else (through, second, *more)
    need(len(holes) <= len(_WIRES), 'at most three Holes')
    blind_index = None
    for index, (wire, hole) in enumerate(zip(_WIRES, holes)):
        need(type(hole) in (Blind, Through), 'expected blind or through Hole')
        is_through = type(hole) is Through
        if not is_through:
            need(blind_index is None and (len(holes) < 3 or index == 1),
                 'blind Hole must fit original place 2')
            blind_index = index
        section = hole.section() if is_through else hole
        section.packets()
        tool = Plate(block, hole.diameter/2, None if is_through else hole.depth, hole.x, hole.y)
        need(tool.through == is_through, 'blind Hole requires a floor')
        for previous in cuts:
            Pair((previous, tool))
        cuts.append(tool)
        sections[_prefix(len(cuts))+'circle'] = (section, wire, is_through)

    j = Journal()
    # Keep the Pocket sketch. Replace each temporary circular sketch with its
    # own Hole section before assigning relative CGM allocation distances.
    resume = None
    previous = 0
    for row in k1.cut_journal(cuts).items:
        if row.name in sections:
            need(resume is None, 'incomplete cutter')
            _section(j, *sections.pop(row.name))
            resume = row.name.removesuffix('circle')+'pad'
        if row.name == resume:
            resume = None
        if resume is None:
            refs = row.refs
            if row.name.endswith(('_btrim', '_ttrim')):
                # Newest opening first, retaining all prior loops in each plane.
                refs = refs[:2]+refs[2:][::-1]
            j.add(row.name, row.kind, refs, row.data, counted=row.counted,
                  flags=row.flags, step=row.tag-previous)
        previous = row.tag
    need(not sections and resume is None, 'missing Hole section')
    return j


def _holes(scope, cell, sketch_support, features, previous, faces, *, pocket, ids):
    """Each Hole replaces the entry cap. Only a through Hole replaces the exit cap."""
    ops = [(i, k) for i, k in features.items() if k in ('Pad', 'Pocket', 'Hole')]
    if pocket:
        need(ops[:2] == [(25, 'Pad'), (62, 'Pocket')] and previous == 85 and len(faces) == 9,
             'unexpected Pocket history')
        entry, wall1, wall2, floor, exit_face, *sides = faces
        carried = [wall1, wall2, floor, *sides]
        key = entry+1
    else:
        need(ops[0] == (25, 'Pad') and previous == 54 and len(faces) == 6, 'unexpected Pad history')
        exit_face, entry, *carried = faces
        key = previous+1
    holes = ops[1+int(pocket):]
    count = sum(wire+'section' in ids for wire in _WIRES)
    need(len(holes) == count and all(k == 'Hole' for _, k in holes), 'Hole history count')
    for n, (op, _) in enumerate(holes):
        prefix = _prefix(n+1+int(pocket))
        mark = '' if prefix == 'cut_' else prefix
        wire = _WIRES[n]
        need(features.get(op+1) == 'Solid' and features.get(op+13) == 'PRTSketch'
             and all(features.get(i) == 'SketchSupport' for i in (op-9, op+15)),
             'unexpected Hole supports')
        # A blind section has a second line and endpoint before its two parameters.
        blind = wire+'bottom' in ids
        tail = ('2DLine', '2DPoint') if blind else ('MFparameter', 'MFparameter')
        need(tuple(features.get(op+i) for i in (22, 23)) == tail
             and (mark+'ttrim' not in ids) == blind, 'Hole section and caps disagree')
        # Preserve the support gaps of the K19/K20 group on each occurrence.
        key = sketch_support(key+6, op-9, prefix)
        section = sketch_support(key+7, op+15, wire+'sec_')
        members = ('edge0', 'vtx0', 'edge1', 'vtx2') if blind else ('edge0', 'vtx0', 'vtx1')
        tool = section+1+len(members)
        result = tool+5
        scope(section, op+13, wire+'section', range(section+1, tool))
        for i, name in enumerate(members, 1):
            cell(section+i, section, wire+name, i)
        scope(tool, op, prefix+'pad', range(tool+1, result), [previous, section])
        body = 'solid' if n+1 == count else prefix+'result'
        if blind:
            # K13's radial edge generates the floor, its axial edge both half walls.
            cell(tool+1, tool, prefix+'bface', parents=[entry])
            cell(tool+2, tool, prefix+'face1', 0, [section+3], used=True)
            cell(tool+3, tool, prefix+'face0', 0, [section+3], used=True)
            cell(tool+4, tool, prefix+'tface', 0, [section+1], used=True)
            nodes = [result+1, tool+2, tool+3, tool+4, exit_face, *carried]
            scope(result, op+1, body, nodes, [tool, previous])
            cell(result+1, result, mark+'btrim', parents=[entry], modified=True)
            carried = [tool+2, tool+3, tool+4, *carried]
            entry = result+1
        else:
            cell(tool+1, tool, prefix+'tface', parents=[exit_face])
            cell(tool+2, tool, prefix+'bface', parents=[entry])
            cell(tool+3, tool, prefix+'face1', 0, [section+1], used=True)
            cell(tool+4, tool, prefix+'face0', 0, [section+1], used=True)
            carried = [tool+3, tool+4, *carried]
            scope(result, op+1, body, [result+1, result+2, *carried], [tool, previous])
            cell(result+1, result, mark+'ttrim', parents=[exit_face], modified=True, used=True)
            cell(result+2, result, mark+'btrim', parents=[entry], modified=True)
            exit_face, entry = result+1, result+2
        previous, key = result, entry+1
    return key


def history(cgm, spec, identity, j):
    pocket = 'cut_circle' in j.ids
    need(sum(r.kind == 'Pocket' for r in parse(spec).rows) == int(pocket), 'Pocket history count')
    after = partial(_holes, pocket=pocket, ids=j.ids)
    return k1.graph(cgm, spec, identity, j, after_pockets=after)
