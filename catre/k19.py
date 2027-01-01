"""R21 experiment. A centered blind circular Pocket followed by an Up To Last Hole."""
from functools import partial

from . import mixed_geometry
from .body_modes import modes
from .display import with_display
from .document import project
from .feature_groups import compose
from .q2 import pack_result
from .spec_stream import parse


def make_spec(part, *, identity, positioned=False):
    pocket, hole = part
    return compose(pocket.base, identity=identity, pocket=pocket, hole=hole, positioned=positioned)


def create(pocket,through,identity,*,positioned=False):
    j = mixed_geometry.journal(pocket,through)
    name = 'K20.CATPart' if positioned else 'K19.CATPart'
    entries = project(identity,name,(pocket,through),check=parse,make=partial(make_spec,positioned=positioned),
                      product_id=identity.line_id+146)
    raw = pack_result(identity,entries,j,graph_builder=lambda c,s,a:mixed_geometry.history(c,s,a,j),
                      mode_builder=modes)
    return with_display(raw,variant='curved')
