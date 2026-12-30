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

    def __post_init__(self):
        need(type(self.stock) is Block and type(self.positioned) is bool, 'invalid Pad or binding')
        if self.recess is not None:
            c = self.recess
            need(type(c) is Plate and c.base == self.stock and not c.through and c.x == c.y == 0,
                 'expected centered blind Pocket on this Pad')
        if self.bore is not None:
            h = self.bore
            need(type(h) is Through, 'through Hole required')
            h.section().packets()
            opening = Plate(self.stock, h.diameter/2, None, h.x, h.y)
            if self.recess:
                Pair((self.recess, opening))
        if self.positioned:
            need(self.recess and self.bore and min(abs(self.bore.x), abs(self.bore.y)) >= .01,
                 'two nonzero Hole offsets require a preceding Pocket')

    def pocket(self, radius, depth):
        """Add one centered blind circular cut before any Hole."""
        need(self.recess is None and self.bore is None, 'Pocket requires a bare Pad')
        return replace(self, recess=Plate(self.stock, radius, depth))

    def hole(self, x, y, diameter, *, positioned=None):
        """Add an Up To Last Hole. With a Pocket, default to two driving offsets."""
        need(self.bore is None, 'only one through Hole supported')
        if positioned is None:
            positioned = self.recess is not None
        return replace(self, bore=Through(x, y, diameter), positioned=positioned)

    def geometry(self):
        """Signed design inputs to the separate CGM and display checker."""
        b, c, h = self.stock, self.recess, self.bore
        return dict(width=b.width, length=b.depth, height=b.height,
                    pocket=(c.radius, c.depth) if c else None,
                    hole=(h.x, h.y, h.diameter) if h else None)

    def _render(self, uid):
        """Share the specification compiler. Geometry and history retain bounded layouts."""
        b, c, h = self.stock, self.recess, self.bore
        make = partial(compose, pocket=c, hole=h, positioned=self.positioned)
        if c and h:
            name = 'K20' if self.positioned else 'K19'
            offset, journal = 146, mixed_geometry.journal(c, h)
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
    need(count in (116, 120), 'unsupported plate layout')
    c, h, _, _ = k19.read(raw, positioned=count == 120)
    return Design(c.base, c, h, count == 120)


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
        kinds = ['Pad'] + (['Pocket'] if design.recess else []) + (['Hole'] if design.bore else [])
        need([s.kind for s in chain] == kinds, 'unconfirmed feature history')
        dims = design.geometry()
        result = plate_measure.check(raw, **dims)
        report = dict(operations=kinds, design_mm=dims, hole_offsets=design.positioned,
                      specification_objects=len(stream.rows), sha256=sha256(raw).hexdigest(),
                      **result)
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
