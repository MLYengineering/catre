"""Experimental R21 CGM and history for flat blind and through Holes after a Pad or Pocket."""
from dataclasses import replace
from functools import partial

from . import k1, k13
from .bore56 import Blind
from .cgm_pad import Journal
from .construct import Block
from .pocket import Pair, Plate, Window, _clear_of_window, _inside_window
from .scope import need
from .sketch_plane import separate_profile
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
_WIRES = ('', 'second_', 'third_', 'fourth_', 'fifth_', 'sixth_', 'seventh_')
# Extended wire rosters are opt-in. The older standalone routes keep their seven-Hole limit.
MAX_POLYGON_HOLES = 11
MAX_ROUNDED_HOLES = 13
_ROUNDED_WIRES = _WIRES + tuple(f'drill{i}_' for i in range(len(_WIRES)+1, MAX_ROUNDED_HOLES+1))
_SLOT_WIRES = _ROUNDED_WIRES[:MAX_POLYGON_HOLES]


def journal(pocket, through, second=None, *more, on_floor=False):
    """Build each Hole in physical order with its own through or blind section."""
    if type(pocket) is Block:
        block, cuts = pocket, []
    elif type(pocket) is Window:
        need(not pocket.through, 'expected blind rectangular Pocket')
        block, cuts = pocket.base, [pocket]
    else:
        need(type(pocket) is Plate and not pocket.through and pocket.x == pocket.y == 0,
             'expected centered blind Pocket')
        block, cuts = pocket.base, [replace(pocket, x=0., y=0.)]
    sections = {}
    holes = (through,) if second is None and not more else (through, second, *more)
    need(len(holes) <= 3 or (len(holes) <= len(_WIRES) and type(pocket) is Block
                             and all(type(h) is Through for h in holes)),
         'extended drilling requires through Holes on a plain Pad')
    need(type(on_floor) is bool and (not on_floor or type(pocket) is Window),
         'expected a terminal floor Hole')
    for index, (wire, hole) in enumerate(zip(_WIRES, holes)):
        need(type(hole) in (Blind, Through), 'expected blind or through Hole')
        is_through = type(hole) is Through
        section = hole.section() if is_through else hole
        section.packets()
        tool = Plate(block, hole.diameter/2, None if is_through else hole.depth, hole.x, hole.y)
        need(tool.through == is_through, 'blind Hole requires a floor')
        for previous in cuts:
            if type(previous) is Window and on_floor and index == len(holes)-1:
                need(_inside_window(tool, previous), 'expected a Hole within the Pocket floor')
            elif type(previous) is Window:
                need(_clear_of_window(tool, previous), 'Hole intersects rectangular Pocket')
            else:
                Pair((previous, tool))
        cuts.append(tool)
        sections[_prefix(len(cuts))+'circle'] = (section, wire, is_through)

    j = _with_sections(k1.cut_journal(cuts, on_floor=on_floor), sections)
    if type(pocket) is Window:
        # Preserve the K5.7 separation of sketch edges and stock-plane trims.
        return separate_profile(j, pocket.cutter)
    return j


def _with_sections(source, sections):
    j = Journal()
    # Keep the Pocket sketch. Replace each temporary circular sketch with its
    # own Hole section before assigning relative CGM allocation distances.
    resume = None
    previous = 0
    for row in source.items:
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


def _holes(scope, cell, sketch_support, features, previous, faces, *, pocket, ids, profile_edges=4, then=None,
           rounded_stock=False):
    """A through Hole replaces its entrance (stock or Pocket floor) and the exit."""
    ops = [(i, k) for i, k in features.items() if k in ('Pad', 'Pocket', 'Hole')]
    floor = None
    if pocket:
        # A rectangular sketch carries four edges and generates four side
        # faces. The result scope follows both the sketch and the cutter.
        rectangular = 'cut_skc0' in ids
        sides, op = (4, 65) if rectangular else (2, 62)
        need(ops[:2] == [(25, 'Pad'), (op, 'Pocket')] and previous == 81+2*sides
             and len(faces) == 7+sides,
             'unexpected Pocket history')
        entry, *walls_and_floor = faces[:sides+2]
        if rectangular:
            floor = walls_and_floor[-1]
        exit_face, *stock_sides = faces[sides+2:]
        carried = [*walls_and_floor, *stock_sides]
        key = entry+1
    else:
        need(ops[0] == (25, 'Pad') and previous == 46+2*profile_edges
             and len(faces) == 2+profile_edges, 'unexpected Pad history')
        exit_face, entry, *carried = faces
        key = previous+1
    holes = ops[1+int(pocket):]
    allowed = _SLOT_WIRES if then is not None and not pocket else _WIRES
    if rounded_stock:
        need(not pocket and then is None and profile_edges == 8, 'expected rounded Hole history')
        allowed = _ROUNDED_WIRES
    wires = tuple(w for w in _ROUNDED_WIRES if w+'section' in ids)
    count = len(wires)
    need(wires == allowed[:count] and len(holes) == count and all(k == 'Hole' for _, k in holes),
         'Hole history count')
    for n, (op, _) in enumerate(holes):
        prefix = _prefix(n+1+int(pocket))
        mark = '' if prefix == 'cut_' else prefix
        wire = wires[n]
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
        body = 'solid' if n+1 == count and then is None else prefix+'result'
        if mark+'floor_inner' in ids:
            # Replace only the old Pocket floor at entry. The stock entrance
            # stays intact for both blind and through termination.
            need(n == count-1 and floor in carried, 'missing terminal Pocket floor')
            carried[carried.index(floor)] = entry
            entry = floor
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
            cell(result+1, result, mark+'ttrim', parents=[exit_face], modified=True, used=then is None)
            cell(result+2, result, mark+'btrim', parents=[entry], modified=True)
            exit_face, entry = result+1, result+2
        previous, key = result, entry+1
    if then is not None:
        need(not pocket and len(carried) == profile_edges+2*count, 'expected only through Holes')
        return then(key, previous, [exit_face, entry, *carried])
    return key


def history(cgm, spec, identity, j):
    shapes = sum(name in j.ids for name in ('cut_circle', 'cut_skc0'))
    kinds = {r.serial:r.kind for r in parse(spec).rows}
    pockets = [n for n, k in kinds.items() if k == 'Pocket']
    need(shapes <= 1 and len(pockets) == shapes, 'Pocket history count')
    if pockets:
        profile = '2DLine' if 'cut_skc0' in j.ids else '2DCircle'
        need(kinds.get(pockets[0]-1) == profile, 'Pocket profile shape')
    after = partial(_holes, pocket=bool(pockets), ids=j.ids)
    return k1.graph(cgm, spec, identity, j, after_pockets=after)
