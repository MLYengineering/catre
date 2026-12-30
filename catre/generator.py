"""Opt-in R21 feature composition for canonical generated XY plates, in mm."""
from dataclasses import dataclass, replace
from functools import partial
from hashlib import sha256
from pathlib import Path
from secrets import randbelow
from struct import error as StructError, unpack
from time import time

from . import body_modes, centered, hole_spec, k1, k13, mixed_geometry, plate_measure, q2
from .cgm_pad import pad_journal
from .check_document import read_regions
from .construct import Block
from .display import with_display
from .document import project
from .feature_groups import compose
from .lineage import confirmed
from .mounting_io import MAX_BYTES, load, publish
from .pocket import Pair, Plate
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
    recess: Plate | None = None
    bore: Through | None = None
    positioned: bool = False
    second: Through | None = None
    # Original Hole number of the first remaining group. Serial order can change.
    slot: int = 1

    def __post_init__(self):
        need(type(self.stock) is Block and type(self.positioned) is bool, 'invalid Pad or binding')
        need(type(self.slot) is int and (self.slot == 1 or
             self.slot == 2 and self.positioned and self.second is None), 'invalid Hole number')
        if self.recess is not None:
            c = self.recess
            need(type(c) is Plate and c.base == self.stock and not c.through and c.x == c.y == 0,
                 'expected centered blind Pocket on this Pad')
        if self.second is not None:
            need(self.positioned and self.bore, 'both Holes must be positioned')
        openings = [self.recess] if self.recess else []
        for h in self.holes:
            need(type(h) is Through, 'through Hole required')
            h.section().packets()
            opening = Plate(self.stock, h.diameter/2, None, h.x, h.y)
            for existing in openings:
                Pair((existing, opening))
            openings.append(opening)
            if self.positioned:
                need(min(abs(h.x), abs(h.y)) >= .01, 'two nonzero Hole offsets required')
        need(not self.positioned or self.bore is not None, 'missing positioned Hole')

    @property
    def holes(self):
        return tuple(h for h in (self.bore, self.second) if h is not None)

    @property
    def hole_slots(self):
        """Persistent numbers for positioned Holes, independent of physical order."""
        return tuple(range(self.slot, self.slot+len(self.holes))) if self.positioned else ()

    def pocket(self, radius, depth):
        """Add one centered blind circular cut before any Hole."""
        need(self.recess is None and self.bore is None, 'Pocket requires a bare Pad')
        return replace(self, recess=Plate(self.stock, radius, depth))

    def without_pocket(self):
        """Remove the centered Pocket but keep the positioned through Holes."""
        need(self.recess and self.positioned, 'removal requires a Pocket and positioned Holes')
        return replace(self, recess=None)

    def insert_pocket(self, radius, depth):
        """Insert a centered blind Pocket between the Pad and the positioned Holes."""
        need(self.recess is None and self.positioned, 'insertion requires positioned Holes on a Pad')
        return replace(self, recess=Plate(self.stock, radius, depth))

    def without_hole(self, number):
        """Remove one member of a pair without renaming or reassigning the survivor."""
        need(self.second is not None and type(number) is int and number in (1, 2),
             'select Hole 1 or 2 of a positioned pair')
        return replace(self, bore=self.second if number == 1 else self.bore,
                       second=None, slot=3-number)

    def hole_pair(self, first, second):
        """Add two positioned Holes from (signed X, signed Y, diameter) triples."""
        need(self.bore is None, 'cannot append a pair to an existing Hole')
        for cut in (first, second):
            need(type(cut) in (tuple, list) and len(cut) == 3, 'expected X, Y and diameter')
        return replace(self, bore=Through(*first), second=Through(*second), positioned=True)

    def hole(self, x, y, diameter, *, positioned=None):
        """Add an Up To Last Hole. A positioned single leaves one numbered place free."""
        need(self.second is None, 'at most two through Holes supported')
        if positioned is None:
            positioned = self.positioned or self.recess is not None
        if self.bore is not None:
            need(self.positioned and positioned is True, 'both Holes must be positioned')
            new = Through(x, y, diameter)
            if self.slot == 2:
                return replace(self, bore=new, second=self.bore, slot=1)
            return replace(self, second=new)
        return replace(self, bore=Through(x, y, diameter), positioned=positioned)

    def geometry(self):
        """Signed design inputs to the separate CGM and display checker."""
        b, c, h = self.stock, self.recess, self.bore
        dims = dict(width=b.width, length=b.depth, height=b.height,
                    pocket=(c.radius, c.depth) if c else None,
                    hole=(h.x, h.y, h.diameter) if h else None)
        if self.second:
            dims['second'] = (self.second.x, self.second.y, self.second.diameter)
        return dims

    def _render(self, uid):
        """Share the specification compiler. Geometry and history retain bounded layouts."""
        b, c, h = self.stock, self.recess, self.bore
        make = partial(compose, pocket=c, hole=h, positioned=self.positioned, second=self.second,
                       slot=self.slot)
        if self.positioned or (c and h):
            if self.second:
                name, offset = ('M5_2' if c else 'M5_3'), 206
            elif not c or self.slot == 2:
                name, offset = ('M5_5' if c else 'M5_4'), 146+60*(self.slot-1)
            else:
                name, offset = ('K20' if self.positioned else 'K19'), 146
            journal = mixed_geometry.journal(c or b, h, self.second)
            history, modes = mixed_geometry.history, body_modes.modes
        elif h:
            name, offset = 'K14', 106
            journal = k13.journal(b, h.section(), through=True)
            history, modes = k13.history, hole_spec.modes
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

    def build(self, *, identity=None):
        """Compile and verify in memory. An explicit Identity permits controlled comparisons."""
        uid = identity if identity is not None else Identity(int(time()), 4096+randbelow(61440))
        need(type(uid) is Identity and uid == Identity(uid.epoch, uid.nonce)
             and all(type(n) is int and 0 < n < 0xffffffff for n in (uid.epoch, uid.nonce)),
             'expected a document identity with default counters')
        raw = self._render(uid)
        recovered, report = inspect(raw)
        need(self == recovered, 'compiled dimensions or constraints differ')
        return raw, report

    def save(self, destination):
        """Publish a verified new document. Never overwrite another file."""
        raw, report = self.build()
        publish(Path(destination), raw)
        return report


def _positioned_layout(stream):
    """Dispatch only. A single first Hole with a Pocket retains K20's strict reader."""
    count = len(stream.rows)
    return count in (93, 132, 159) or (count == 120 and 'Bore_Through_2' in stream.words)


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
    if _positioned_layout(stream):
        return _positioned(raw, stream)
    need(count in (116, 120), 'unsupported plate layout')
    c, h, _, _ = k19.read(raw, positioned=count == 120)
    return Design(c.base, c, h, count == 120)


def _positioned(raw, stream):
    """Bind each driver to its own sketches, prior solid and history walls."""
    from .feature_groups import read_positioned
    from .radius import verify_radius
    from .sketch_dimension import verify_dimensions
    from tools import key80, lineage70, pocket73, solver77, table61, update57
    from tools.mixed55 import Experiment

    e = Experiment(raw)
    holes, slot = read_positioned(e.s)
    with_pocket = len(stream.rows) in (120, 159)
    expected = ['Pad'] + (['Pocket'] if with_pocket else []) + ['Hole'] * len(holes)
    need([v.kind for v in e.chain] == expected, 'positioned Hole history')
    pad_step = e.chain[0]
    centered._root_refs(e.s, e.chain[-1].operation)
    need(body_modes.modes(e.s) == read_regions(raw)[30].payload, 'body mode disagreement')
    key80.bindings(e.s)
    constraints = 8 + int(with_pocket) + 2*len(holes)
    need([n for _, n, _, _ in solver77.ordinals(e)] == list(range(1, constraints+1)),
         'constraint ordinals')
    width, length = verify_dimensions(e.s, e.rows, e.w, pad_step.sketch, centered=True)
    height = e.length(e.link(pad_step.operation, 'EndLimit', 'Limit'), 'Length', 'Length')['mm']
    stock = Block(e.node(width-1, 'LENGTH').value, e.node(length-1, 'LENGTH').value, height)
    cut, kept = None, set()
    if with_pocket:
        profile = pocket73.trace(raw)
        radius = verify_radius(e.s, stream, e.nodes, sk=e.chain[1].sketch)
        need(radius['stored'] == profile['radius_mm'] and profile['center_mm'] == [0, 0],
             'expected centered Pocket')
        cut = Plate(stock, radius['stored'], profile['depth_mm'])
        kept = {profile['floor'], *(wall for _, wall in profile['walls'])}
    rows = e.run()['records'][-len(holes):]
    stages = lineage70.trace(raw, after_pocket=with_pocket)['stages']
    for step, bore, row, stage in zip(e.chain[-len(holes):], holes, rows, stages, strict=True):
        i = step.operation
        limit = e.link(i, 'EndLimit', 'SimpleLimit')
        init = update57.tagged(e, limit, 'Init')
        need(e.fields(limit)['Init'] == (i, 'ResultIN') and init['tag'] == 'd4'
             and init['oid'] == e.node(step.prior, 'Solid').ident, 'Hole limit predecessor')
        need(table61.evidence(e, i)['thread']['state'] == 'smooth'
             and row['length']['mm'] == height and len(row['section_points']) == 2
             and row['section_points'][0]['xy'][0] == 12
             and row['point']['xy'] == [bore.x, bore.y] and row['diameter']['mm'] == bore.diameter,
             'through Hole or position disagreement')
        need(kept <= set(stage['carried']) and len(stage['replacements']) == 2,
             'earlier walls or cap replacements missing')
        kept.update(stage['faces'][0]['cells'])
    return Design(stock, cut, holes[0], True, second=holes[1] if len(holes) == 2 else None,
                  slot=slot)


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
