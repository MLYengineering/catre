"""Opt-in R21 feature composition for canonical generated XY plates, in mm."""
from dataclasses import dataclass, replace
from functools import partial
from hashlib import sha256
from pathlib import Path
from secrets import randbelow
from struct import error as StructError, unpack
from time import time

from . import body_modes, centered, hole_spec, k1, k13, mixed_geometry, plate_measure, q2
from .bore56 import Blind
from .cgm_pad import pad_journal
from .check_document import read_regions
from .construct import Block
from .display import with_display
from .document import project
from .feature_groups import MAX_THROUGH, compose, validate_groups
from .lineage import confirmed
from .mounting_io import MAX_BYTES, load, publish
from .pocket import Pair, Plate, Window, _clear_of_window, _inside_window
from .product import Identity
from .scope import need
from .spec_stream import parse
from .through63 import Through


def pad(width, length, height):
    """Start an immutable design, centered on XY with the bottom at Z = 0."""
    return Design(Block(width, length, height))


@dataclass(frozen=True)
class Design:
    stock: Block
    recess: Plate | Window | None = None
    groups: tuple[tuple[int, Through | Blind], ...] = ()
    positioned: bool = False
    floor_slot: int | None = None

    def __post_init__(self):
        need(type(self.stock) is Block and type(self.positioned) is bool, 'invalid Pad or binding')
        need(type(self.groups) is tuple, 'expected immutable Hole groups')
        if self.positioned or self.groups:
            validate_groups(self.groups)
            need(len(self.groups) <= 3 or self.recess is None, 'extended drilling requires a plain Pad')
            need(self.positioned or self.groups[-1][0] == 1, 'only one free Hole supported')
        if self.recess is not None:
            c = self.recess
            need((type(c) is Window or type(c) is Plate and c.x == c.y == 0)
                 and c.base == self.stock and not c.through, 'expected centered blind Pocket on this Pad')
            if type(c) is Window:
                need(not self.groups or self.positioned, 'rectangular Pocket requires positioned Holes')
        if self.floor_slot is not None:
            need(type(self.floor_slot) is int and type(self.recess) is Window and self.positioned
                 and self.floor_slot == self.groups[-1][0],
                 'floor Hole must be last, after a rectangular Pocket')
        openings = [self.recess] if type(self.recess) is Plate else []
        for number, h in self.groups:
            if type(h) is Blind:
                h.packets()
                need(self.positioned and h.depth < self.stock.height, 'blind Hole must leave a floor')
                opening = Plate(self.stock, h.diameter/2, h.depth, h.x, h.y)
            else:
                h.section().packets()
                opening = Plate(self.stock, h.diameter/2, None, h.x, h.y)
            if number == self.floor_slot:
                need(_inside_window(opening, self.recess), 'Hole must stay inside the rectangular Pocket floor')
            elif type(self.recess) is Window:
                need(_clear_of_window(opening, self.recess), 'Hole intersects rectangular Pocket')
            for existing in openings:
                Pair((existing, opening))
            openings.append(opening)
            if self.positioned:
                need(all(v == 0 or abs(v) >= .01 for v in (h.x, h.y)), 'offset below 0.01 mm')
                if not h.x or not h.y:
                    need(self.recess is None and not self.has_blind,
                         'axis coincidences require through Holes on a plain Pad')

    @property
    def holes(self):
        return tuple(h for _, h in self.groups)

    @property
    def bore(self):
        return self.groups[0][1] if self.groups else None

    @property
    def second(self):
        return self.groups[1][1] if len(self.groups) > 1 else None

    @property
    def slot(self):
        return self.groups[0][0] if self.groups else 1

    @property
    def hole_slots(self):
        """Stable numbers, independent of record and geometry indices."""
        return tuple(i for i, _ in self.groups) if self.positioned else ()

    @property
    def has_blind(self):
        return any(type(h) is Blind for _, h in self.groups)

    def pocket(self, radius, depth):
        """Add one centered blind circular cut before any Hole."""
        need(self.recess is None and self.bore is None, 'Pocket requires a bare Pad')
        return replace(self, recess=Plate(self.stock, radius, depth))

    def rectangular_pocket(self, width, length, depth):
        """Insert a centered, dimensioned blind rectangle before any positioned Holes."""
        need(self.recess is None, 'Pad already has a Pocket')
        return replace(self, recess=Window(self.stock, Block(width, length, depth)))

    def without_pocket(self):
        """Remove the centered Pocket but keep the positioned Holes."""
        need(self.recess and self.positioned, 'removal requires a Pocket and positioned Holes')
        need(self.floor_slot is None, 'remove the floor Hole before its Pocket')
        return replace(self, recess=None)

    def insert_pocket(self, radius, depth):
        """Insert a centered blind Pocket between the Pad and the positioned Holes."""
        need(self.recess is None and self.positioned, 'insertion requires positioned Holes on a Pad')
        return replace(self, recess=Plate(self.stock, radius, depth))

    def without_hole(self, number):
        """Removing the only floor Hole can also restore the standalone rectangular Pocket."""
        need(type(number) is int and number in self.hole_slots and
             (len(self.groups) > 1 or self.floor_slot == number),
             'select a present member of a positioned Hole group')
        groups = tuple(g for g in self.groups if g[0] != number)
        return replace(self, groups=groups, positioned=bool(groups),
                       floor_slot=None if number == self.floor_slot else self.floor_slot)

    def hole_pair(self, first, second):
        """Add two positioned Holes from (signed X, signed Y, diameter) triples."""
        need(not self.groups, 'cannot append a pair to an existing Hole')
        for cut in (first, second):
            need(type(cut) in (tuple, list) and len(cut) == 3, 'expected X, Y and diameter')
        return self.hole(*first, positioned=True).hole(*second)

    def hole(self, x, y, diameter, *, positioned=None, number=None):
        """Add a through Hole in the lowest vacant place or a specified numbered place."""
        if positioned is None:
            positioned = self.positioned or self.recess is not None or number is not None
        if number is None:
            number = next((i for i in range(1, 4) if i not in self.hole_slots), None)
        else:
            need(positioned is True, 'number requires a positioned Hole')
        if positioned:
            need(x and y, 'use axis_hole for an exact point-on-axis constraint')
        return self._add(number, Through(x, y, diameter), positioned)

    def through_pattern(self, holes):
        """Install an ordered list of independent (x, y, diameter) through Holes on bare stock."""
        need(not self.groups and self.recess is None, 'expected a bare Pad')
        need(type(holes) in (tuple, list) and 1 <= len(holes) <= MAX_THROUGH,
             'R21 writer limited to seven Holes')
        groups = []
        for number, bore in enumerate(holes, 1):
            need(type(bore) in (tuple, list) and len(bore) == 3, 'expected X, Y and diameter')
            x, y, d = bore
            groups.append((number, Through(x, y, d)))
        return replace(self, groups=tuple(groups), positioned=True)

    def axis_hole(self, x, y, diameter, *, number=1):
        """A through Hole with one or both coordinates constrained to zero."""
        need(x == 0 or y == 0, 'expected a Hole on a sketch axis')
        return self._add(number, Through(x, y, diameter), True)

    def blind_hole(self, x, y, diameter, depth, *, number=2):
        """Add a flat-bottom Hole at Z = 0. Keep the original shorthand for Hole 2."""
        return self._add(number, Blind(x, y, diameter, depth), True)

    def floor_hole(self, x, y, diameter, *, number=3):
        """Through the remaining stock inside a blind rectangular Pocket, sketch on XY."""
        need(self.floor_slot is None, 'only one floor Hole supported')
        return self._add(number, Through(x, y, diameter), True, on_floor=True)

    def floor_blind_hole(self, x, y, diameter, depth, *, number=3):
        """Terminal flat-bottom cut. Depth is the end Z measured from the XY sketch plane."""
        need(self.floor_slot is None, 'only one floor Hole supported')
        return self._add(number, Blind(x, y, diameter, depth), True, on_floor=True)

    def _add(self, number, bore, positioned, *, on_floor=False):
        if self.groups:
            need(self.positioned and positioned is True, 'all Holes must be positioned')
        need(type(number) is int and 1 <= number <= 3 and number not in self.hole_slots,
             'expected an unused Hole number from 1 to 3')
        groups = tuple(sorted((*self.groups, (number, bore))))
        return replace(self, groups=groups, positioned=positioned,
                       floor_slot=number if on_floor else self.floor_slot)

    def geometry(self):
        """Geometry uses physical cut order. See hole_slots for the driver numbers."""
        b, c = self.stock, self.recess
        if type(c) is Window:
            pocket = c.cutter.width, c.cutter.depth, c.cutter.height
        else:
            pocket = (c.radius, c.depth) if c else None
        dims = dict(width=b.width, length=b.depth, height=b.height, pocket=pocket, hole=None)
        for key, h in zip(('hole', 'second', 'third'), self.holes):
            dims[key] = (h.x, h.y, h.diameter) + ((h.depth,) if type(h) is Blind else ())
        if len(self.groups) > 3:
            dims['extra_holes'] = tuple((h.x, h.y, h.diameter) for h in self.holes[3:])
        return dims

    def _render(self, uid, *, free_slots=()):
        """Share the specification compiler. Geometry and history retain bounded layouts."""
        b, c, h = self.stock, self.recess, self.bore
        make = (partial(compose, pocket=c, positioned=True, groups=self.groups, free_slots=free_slots)
                if self.positioned else partial(compose, pocket=c, hole=h))
        if self.positioned or (c and h):
            if len(self.groups) > 3:
                name, offset = 'M5_10', 146+60*(len(self.groups)-1)
            elif type(c) is Window:
                name = 'M5_9' if self.floor_slot else 'M5_8'
                offset = 146+60*(self.hole_slots[-1]-1)
            elif self.has_blind:
                name, offset = 'M5_7', 146+60*(self.hole_slots[-1]-1)
            elif 3 in self.hole_slots:
                name, offset = 'M5_6', 266
            elif self.second:
                name, offset = ('M5_2' if c else 'M5_3'), 206
            elif not c or self.slot == 2:
                name, offset = ('M5_5' if c else 'M5_4'), 146+60*(self.slot-1)
            else:
                name, offset = ('K20' if self.positioned else 'K19'), 146
            journal = mixed_geometry.journal(c or b, *self.holes, on_floor=self.floor_slot is not None)
            history, modes = mixed_geometry.history, body_modes.modes
        elif h:
            name, offset = 'K14', 106
            journal = k13.journal(b, h.section(), through=True)
            history, modes = k13.history, hole_spec.modes
        elif type(c) is Window:
            from tools import k57
            return k57.build([b.width, b.depth, b.height], list(self.geometry()['pocket']), uid)[0]
        elif c:
            name, offset, journal = 'K2', 87, k1.journal(c)
            history, modes = k1.graph, k1.modes
        else:
            entries = project(uid, 'Q2.CATPart', b, make=make)
            return with_display(q2.pack_result(uid, entries, pad_journal(b)))
        entries = project(uid, name+'.CATPart', b, check=parse, make=make,
                          product_id=uid.line_id+offset)
        raw = q2.pack_result(uid, entries, journal, mode_builder=modes,
                             graph_builder=lambda cg, spec, a: history(cg, spec, a, journal))
        return with_display(raw, variant='curved')

    def _build_with_free_centres(self, free_slots):
        """Studio supplies the binding per numbered Hole. The positioned editor remains strict."""
        need(self.positioned and free_slots, 'expected numbered Holes with free centres')
        raw = self._render(Identity(int(time()), 4096+randbelow(61440)), free_slots=free_slots)
        regions = read_regions(raw)
        spec = regions[16].payload
        recovered = _positioned(raw, parse(spec), free_slots=free_slots)
        need(self == recovered, 'compiled Hole groups differ')
        chain = confirmed(spec, regions[23].payload)
        expected = ['Pad'] + (['Pocket'] if self.recess else []) + ['Hole'] * len(self.holes)
        need([s.kind for s in chain] == expected, 'unconfirmed feature history')
        plate_measure.check(raw, **self.geometry())
        return raw

    def build(self, *, identity=None, verify_structure=False):
        """Compile and verify in memory. An explicit Identity permits controlled comparisons."""
        uid = identity if identity is not None else Identity(int(time()), 4096+randbelow(61440))
        need(type(uid) is Identity and uid == Identity(uid.epoch, uid.nonce)
             and all(type(n) is int and 0 < n < 0xffffffff for n in (uid.epoch, uid.nonce)),
             'expected a document identity with default counters')
        raw = self._render(uid)
        recovered, report = inspect(raw)
        need(self == recovered, 'compiled dimensions or constraints differ')
        if verify_structure:
            from .structure_check import check
            report['structure'] = check(raw)
            need(report['structure']['operations'] == report['operations'], 'history and roster disagree')
        return raw, report

    def save(self, destination):
        """Publish a verified new document. Never overwrite another file."""
        raw, report = self.build()
        publish(Path(destination), raw)
        return report


def _positioned_layout(stream):
    """Dispatch only. A single first Hole with a Pocket retains K20's strict reader."""
    count = len(stream.rows)
    blind = sum(alias in stream.words for alias in ('Bore_Blind', 'Bore_Blind_2', 'Bore_Blind_3'))
    rectangle = 'Pocket_Rect' in stream.words
    if not blind and not any(r.kind == 'Pocket' for r in stream.rows) and 'Offset' in stream.words:
        holes = sum(r.kind == 'Hole' for r in stream.rows)
        # A point-on-axis constraint omits the corresponding distance row.
        return 1 <= holes <= MAX_THROUGH and 54+37*holes <= count <= 54+39*holes
    if blind or rectangle:
        # One radial line and endpoint per flat floor. Exact aliases and
        # depth ownership are checked separately via the feature links.
        holes = sum(row.kind == 'Hole' for row in stream.rows)
        prefix = 81 if any(row.kind == 'Pocket' for row in stream.rows) else 54
        return max(1, blind) <= holes <= 3 and count == (94 if rectangle else prefix) + 39*holes + 2*blind
    return count in (93, 132, 159, 171, 198) or (
        count == 120 and any(f'Bore_Through_{i}' in stream.words for i in (2, 3)))


def _recover(raw, stream):
    """Dispatch by shape only to select a strict reader. Exact full replay follows."""
    from tools import k14, k19

    count = len(stream.rows)
    if count == 52:
        return pad(*q2.verify_q2(raw)['geometry_check']['stored_mm'])
    if count == 81:
        model, _ = centered.inspect(raw)
        _, c = model.native_model()
        return Design(c.base, c)
    if count == 87:
        seen = k14.check(raw)
        return pad(*seen['stock_mm']).hole(**seen['bore_mm'])
    if count == 94:
        from .k5 import read_window
        window = read_window(read_regions(raw)[16].payload)
        return Design(window.base, window)
    if _positioned_layout(stream):
        return _positioned(raw, stream)
    need(count in (116, 120), 'unsupported plate layout')
    c, h, _, _ = k19.read(raw, positioned=count == 120)
    return Design(c.base, c, ((1, h),), count == 120)


def _positioned(raw, stream, *, free_slots=()):
    """Bind each driver to its own sketches, prior solid and history walls."""
    from .feature_groups import _read_chain
    from .radius import verify_radius
    from .sketch_dimension import verify_dimensions
    from tools import key80, lineage70, pocket73, solver77, table61, update57
    from tools.mixed55 import Experiment

    e = Experiment(raw)
    groups, window = _read_chain(e.s, free_slots=free_slots)
    holes = [h for _, h in groups]
    with_pocket = any(row.kind == 'Pocket' for row in stream.rows)
    expected = ['Pad'] + (['Pocket'] if with_pocket else []) + ['Hole'] * len(holes)
    need([v.kind for v in e.chain] == expected, 'positioned Hole history')
    pad_step = e.chain[0]
    centered._root_refs(e.s, e.chain[-1].operation)
    need(body_modes.modes(e.s) == read_regions(raw)[30].payload, 'body mode disagreement')
    key80.bindings(e.s)
    rectangle = window is not None
    constraints = 8 + (8 if rectangle else int(with_pocket)) + 2*(len(holes)-len(free_slots))
    need([n for _, n, _, _ in solver77.ordinals(e)] == list(range(1, constraints+1)),
         'constraint ordinals')
    width, length = verify_dimensions(e.s, e.rows, e.w, pad_step.sketch, centered=True)
    height = e.length(e.link(pad_step.operation, 'EndLimit', 'Limit'), 'Length', 'Length')['mm']
    stock = Block(e.node(width-1, 'LENGTH').value, e.node(length-1, 'LENGTH').value, height)
    cut, kept = None, set()
    if rectangle:
        from .cgm_check import objects
        from .k5 import rectangle_history
        from .scope import read_graph

        cut = window
        need(cut.base == stock, 'rectangle stock disagreement')
        regions = read_regions(raw)
        scopes, cells, _ = read_graph(regions[23].payload)
        cgm = regions[20].payload
        _, _, kept = rectangle_history(cgm, objects(cgm), {s.feature: s for s in scopes.values()},
                                       cells, e.chain[1].sketch, cut, require_local_plane=True)
    elif with_pocket:
        profile = pocket73.trace(raw)
        radius = verify_radius(e.s, stream, e.nodes, sk=e.chain[1].sketch)
        need(radius['stored'] == profile['radius_mm'] and profile['center_mm'] == [0, 0],
             'expected centered Pocket')
        cut = Plate(stock, radius['stored'], profile['depth_mm'])
        kept = {profile['floor'], *(wall for _, wall in profile['walls'])}
    rows = e.run()['records'][-len(holes):]
    stages = lineage70.trace(raw, after_pocket=with_pocket)['stages']
    floor_slot = None
    for step, bore, row, stage in zip(e.chain[-len(holes):], holes, rows, stages, strict=True):
        i = step.operation
        limit = e.link(i, 'EndLimit', 'SimpleLimit')
        init = update57.tagged(e, limit, 'Init')
        need(e.fields(limit)['Init'] == (i, 'ResultIN') and init['tag'] == 'd4'
             and init['oid'] == e.node(step.prior, 'Solid').ident, 'Hole limit predecessor')
        blind = type(bore) is Blind
        need(table61.evidence(e, i)['thread']['state'] == 'smooth'
             and row['length']['mm'] == (bore.depth if blind else height)
             and len(row['section_points']) == (3 if blind else 2)
             and row['section_points'][0]['xy'][0] == (bore.depth if blind else 12)
             and row['point']['xy'] == [bore.x, bore.y] and row['diameter']['mm'] == bore.diameter,
             'Hole extent or position disagreement')
        if 'floor_entry' in stage:
            entry = stage['floor_entry']
            need(rectangle and i == e.chain[-1].operation and entry['old'] in kept
                 and entry['z'] == cut.cutter.height
                 and (entry['end_z'] == bore.depth if blind else entry['exit_z'] == height),
                 'floor Hole predecessor')
            kept.remove(entry['old'])
            floor_slot = groups[-1][0]
        need(kept <= set(stage['carried']) and len(stage['replacements']) == (1 if blind else 2)
             and [face['role'] for face in stage['faces']] == (['floor', 'wall'] if blind else ['wall']),
             'missing earlier surface or wrong Hole termination')
        for face in stage['faces']:
            kept.update(face['cells'])
    return Design(stock, cut, groups, positioned=True, floor_slot=floor_slot)


def _illustrated_pad(spec, stream, uid):
    """Replay the generated L1 variant, including its stock thumbnail."""
    from .preview import attach, stream as preview
    from .r21_trial import dimensions, node
    from .spec_stream import assemble, build

    stock = dimensions(spec, stream)
    uid = replace(uid, line_id=node(spec, stream, 21).ident)
    entries = project(uid, 'Q2.CATPart', stock,
                      make=lambda b, *, identity: assemble(build(b, identity=identity), visual=True))
    part = q2.pack_result(uid, entries, pad_journal(stock))
    return Design(stock), attach(with_display(part), preview(stock.width, stock.depth, stock.height))


def inspect(raw):
    """Recover a canonical design with its own identity and check the saved result."""
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'expected small generated plate')
    try:
        regions = read_regions(raw)
        host, nonce, epoch, slot = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
        need((host, slot) == (0x56c00008, 0x3b), 'unsupported document family')
        spec = regions[16].payload
        stream = parse(spec)
        uid = Identity(epoch, nonce)
        if len(stream.rows) == 52 and any(r.name == 'CATPreview' for r in regions.values()):
            design, replay = _illustrated_pad(spec, stream, uid)
            need(replay == raw, 'noncanonical illustrated Pad')
        elif len(stream.rows) == 79:
            # Only import a canonical circle layout after its editor's full replay.
            from .editor import _decode
            from .pocket import read_plate

            model = _decode(raw)
            need(model.family in ('K5.9', 'K5.11', 'K5.12', 'K5.13'), 'unsupported circle source')
            cut = read_plate(spec, blind=True)
            design = Design(cut.base, cut)
        else:
            design = _recover(raw, stream)
            need(design._render(uid) == raw, 'noncanonical plate')
        chain = confirmed(spec, regions[23].payload)
        kinds = ['Pad'] + (['Pocket'] if design.recess else []) + ['Hole'] * len(design.holes)
        need([s.kind for s in chain] == kinds, 'unconfirmed feature history')
        dims = design.geometry()
        result = plate_measure.check(raw, **dims)
        report = dict(operations=kinds, design_mm=dims, hole_offsets=design.positioned,
                      specification_objects=len(stream.rows), sha256=sha256(raw).hexdigest(),
                      **result)
        if design.positioned:
            report['hole_slots'] = list(design.hole_slots)
        if design.floor_slot is not None:
            report['floor_slot'] = design.floor_slot
        return design, report
    except (StructError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError,
            RecursionError, AssertionError, StopIteration) as exc:
        raise ValueError('unsupported or inconsistent generated plate') from exc


def reopen(path, *, expected_sha256=None):
    """Recover a supported source without a sidecar. Reject unknown revisions or layouts."""
    path = Path(path)
    need(not path.is_symlink(), 'use a regular input')
    raw = load(path)
    if expected_sha256 is not None:
        need(sha256(raw).hexdigest() == expected_sha256, 'source revision changed')
    return inspect(raw)[0]
