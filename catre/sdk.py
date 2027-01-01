"""Experimental read-only CATPart SDK. See docs/SDK.md for supported evidence."""
from dataclasses import asdict
from pathlib import Path
from struct import error as StructError

from . import _framed_graph, _older_graph
from ._catalog import entries, storage_type
from ._graph_model import Graph, Impact, Node, Reference, Scalar

__all__ = ['read', 'decode', 'decode_spec', 'Graph', 'Impact', 'Node', 'Reference', 'Scalar']
LIMIT = 40_000_000
_HEADERS = (b'SPEC', b'OSMN', b'OSMB', b'OSMX')


def _specification(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError('expected at most 40 MB of CATPart bytes')
    rows = entries(raw, byte_budget=len(raw))
    parents = [parent for name, kind, data, _, parent in rows if kind == 2 and
               name == 'CATStorageProperty' and storage_type(data) == 'CATPrtCont']
    if len(parents) != 1:
        raise ValueError('expected one specification container')
    bodies = [data for name, kind, data, _, parent in rows if kind == 2 and
              name.startswith('Cont_') and parent == parents[0] and data[:4] in _HEADERS]
    if len(bodies) != 1:
        raise ValueError('expected one specification body')
    return bodies[0]


def decode_spec(spec: bytes) -> Graph:
    """Read one logical CATPrtCont stream, with offsets relative to that stream."""
    if not isinstance(spec, bytes) or len(spec) > LIMIT:
        raise ValueError('expected at most 40 MB of specification bytes')
    try:
        if spec[:4] == b'OSMX':
            return _framed_graph.decode(spec)
        if spec[:4] in (b'SPEC', b'OSMN', b'OSMB'):
            return _older_graph.decode(spec)
    except (ValueError, KeyError, IndexError, StructError, RecursionError, OverflowError) as exc:
        raise ValueError('unsupported or malformed specification') from exc
    raise ValueError('unknown specification header')


def decode(raw: bytes) -> Graph:
    """Read one complete CATPart without retaining the source or any external references."""
    return decode_spec(_specification(raw))


def read(path: str | Path) -> Graph:
    """Read a local CATPart with a size limit. No implicit downloads or updates."""
    with Path(path).open('rb') as stream:
        return decode(stream.read(LIMIT+1))


def main(argv=None):
    """Report counts by default. Local details may contain private design names."""
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part', type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--impact', type=int, help='trace a local serial through synchronized links')
    choice.add_argument('--dimensions', nargs='?', const='', metavar='KIND',
                        help='show stored dimensions, optionally below an exact owner kind')
    choice.add_argument('--graph', action='store_true', help='include all objects and links for local analysis')
    args = parser.parse_args(argv)
    try:
        g = read(args.part)
        out = dict(schema='catre.graph/1', summary=g.summary(), native_edit_verified=False)
        if args.graph:
            out['graph'] = asdict(g)
        if args.dimensions is not None:
            out['dimensions'] = [asdict(n) for n in g.dimensions(under=args.dimensions or None, include_compact=True)]
        if args.impact is not None:
            out['lineage'] = [asdict(n) for n in g.lineage(args.impact)]
            out['impact'] = asdict(g.impact(args.impact))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
