"""Experimental R21 CGM and history for a centered Pocket then one or two through Holes."""
from dataclasses import replace
from functools import partial

from . import k1, k13
from .cgm_pad import Journal
from .pocket import Pair, Plate
from .scope import need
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


def journal(pocket, through, second=None):
    need(type(pocket) is Plate and not pocket.through and pocket.x == pocket.y == 0,
         'expected centered blind Pocket')
    cuts = [replace(pocket, x=0., y=0.)]
    sections = {}
    holes = [through] if second is None else [through, second]
    for i, hole in enumerate(holes, 2):
        need(type(hole) is Through, 'expected through Hole')
        section = hole.section()
        section.packets()
        tool = Plate(pocket.base, hole.diameter/2, None, hole.x, hole.y)
        for previous in cuts:
            Pair((previous, tool))
        cuts.append(tool)
        sections[f'cut{i}_circle'] = (section, '' if i == 2 else 'second_')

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


def _through(scope, cell, sketch_support, features, previous, faces, *, count):
    """For each through Hole replace the two caps and carry all older walls forward."""
    ops = [(i, k) for i, k in features.items() if k in ('Pad', 'Pocket', 'Hole')]
    need(ops[:2] == [(25, 'Pad'), (62, 'Pocket')] and previous == 85 and len(faces) == 9,
         'unexpected Pocket history')
    holes = ops[2:]
    need(len(holes) == count and all(k == 'Hole' for _, k in holes), 'Hole history count')
    entry, wall1, wall2, floor, exit_face, *sides = faces
    carried = [wall1, wall2, floor, *sides]
    key = entry+1
    for n, (op, _) in enumerate(holes):
        prefix = f'cut{n+2}_'
        wire = '' if n == 0 else 'second_'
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
        cell(result+1, result, prefix+'ttrim', parents=[exit_face], modified=True, used=True)
        cell(result+2, result, prefix+'btrim', parents=[entry], modified=True)
        exit_face, entry = result+1, result+2
        previous, key = result, result+3
    return key


def history(cgm, spec, identity, j):
    after = partial(_through, count=2 if 'cut3_pad' in j.ids else 1)
    return k1.graph(cgm, spec, identity, j, after_pockets=after)
