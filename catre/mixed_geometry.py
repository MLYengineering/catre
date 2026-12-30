"""Experimental R21 CGM and history for through Holes, with an optional preceding Pocket."""
from dataclasses import replace
from functools import partial

from . import k1, k13
from .cgm_pad import Journal
from .construct import Block
from .pocket import Pair, Plate
from .scope import need
from .spec_stream import parse
from .through63 import Through


def _section(j, section, prefix):
    """Allocate an independent ZX sketch, keeping references inside this group."""
    wire = Journal()
    k13.section(wire, section, through=True)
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
    """Build up to three through cuts on bare stock or after a centered blind Pocket."""
    if type(pocket) is Block:
        block, cuts = pocket, []
    else:
        need(type(pocket) is Plate and not pocket.through and pocket.x == pocket.y == 0,
             'expected centered blind Pocket')
        block, cuts = pocket.base, [replace(pocket, x=0., y=0.)]
    sections = {}
    holes = (through,) if second is None and not more else (through, second, *more)
    need(len(holes) <= len(_WIRES), 'at most three through Holes')
    for wire, hole in zip(_WIRES, holes):
        need(type(hole) is Through, 'expected through Hole')
        section = hole.section()
        section.packets()
        tool = Plate(block, hole.diameter/2, None, hole.x, hole.y)
        for previous in cuts:
            Pair((previous, tool))
        cuts.append(tool)
        sections[_prefix(len(cuts))+'circle'] = (section, wire)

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


def _through(scope, cell, sketch_support, features, previous, faces, *, pocket, count):
    """For each through Hole replace the two caps and carry all older walls forward."""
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
    need(len(holes) == count and all(k == 'Hole' for _, k in holes), 'Hole history count')
    for n, (op, _) in enumerate(holes):
        prefix = _prefix(n+1+int(pocket))
        mark = '' if prefix == 'cut_' else prefix
        wire = _WIRES[n]
        need(features.get(op+1) == 'Solid' and features.get(op+13) == 'PRTSketch'
             and all(features.get(i) == 'SketchSupport' for i in (op-9, op+15)),
             'unexpected Hole supports')
        # Preserve the support gaps of the K19/K20 group on each occurrence.
        key = sketch_support(key+6, op-9, prefix)
        section = sketch_support(key+7, op+15, wire+'sec_')
        tool, result = section+4, section+9
        scope(section, op+13, wire+'section', range(section+1, tool))
        for i, name in enumerate(('edge0', 'vtx0', 'vtx1'), 1):
            cell(section+i, section, wire+name, i)
        scope(tool, op, prefix+'pad', range(tool+1, result), [previous, section])
        cell(tool+1, tool, prefix+'tface', parents=[exit_face])
        cell(tool+2, tool, prefix+'bface', parents=[entry])
        cell(tool+3, tool, prefix+'face1', 0, [section+1], used=True)
        cell(tool+4, tool, prefix+'face0', 0, [section+1], used=True)
        carried = [tool+3, tool+4, *carried]
        body = 'solid' if n+1 == count else prefix+'result'
        scope(result, op+1, body, [result+1, result+2, *carried], [tool, previous])
        cell(result+1, result, mark+'ttrim', parents=[exit_face], modified=True, used=True)
        cell(result+2, result, mark+'btrim', parents=[entry], modified=True)
        exit_face, entry = result+1, result+2
        previous, key = result, result+3
    return key


def history(cgm, spec, identity, j):
    pocket = 'cut_circle' in j.ids
    need(sum(r.kind == 'Pocket' for r in parse(spec).rows) == int(pocket), 'Pocket history count')
    count = sum(wire+'section' in j.ids for wire in _WIRES)
    after = partial(_through, pocket=pocket, count=count)
    return k1.graph(cgm, spec, identity, j, after_pockets=after)
