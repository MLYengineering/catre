"""Generate or inspect one catre H-047 part. Circular sketch inputs use radius in mm."""
import argparse
import json
from pathlib import Path
import secrets
from struct import error
import time

from catre.centered import compile_design, inspect, parse_design
from catre.product import Identity
from catre.scope import need


def write(source, output, *, legacy_base=False):
    need(output.suffix.lower() == '.catpart', 'expected a .CATPart output')
    design = parse_design(source.read_text(encoding='utf-8'))
    identity = Identity(int(time.time()), 4096 + secrets.randbelow(61440))
    raw, report = compile_design(design, identity, legacy_base=legacy_base)
    with output.open('xb') as f:
        f.write(raw)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='action', required=True)
    build = modes.add_parser('build')
    build.add_argument('source', type=Path)
    build.add_argument('output', type=Path)
    build.add_argument('--legacy-base', action='store_true', help='use the original K5.9 base')
    read = modes.add_parser('inspect')
    read.add_argument('part', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'build':
            report = write(args.source, args.output, legacy_base=args.legacy_base)
        else:
            design, report = inspect(args.part.read_bytes())
            report['resolved_graph'] = design.as_dict()
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, KeyError, IndexError, TypeError, OSError, OverflowError, error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
