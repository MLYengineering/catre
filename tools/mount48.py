"""Generate or inspect a synthetic R21 K9 or K10 mounting plate. Source circle sizes are radii."""
import argparse
import json
from pathlib import Path
import secrets
from struct import error
import time

from catre.mounting import parse_design, compile_design, inspect
from catre.product import Identity
from catre.mounting_io import load, publish
from catre.scope import need


def write(source, output):
    need(output.suffix.lower()=='.catpart', 'expected a .CATPart filename')
    design = parse_design(load(source).decode('utf-8'))
    raw, report = compile_design(design,Identity(int(time.time()),4096+secrets.randbelow(61440)))
    publish(output,raw)
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='operation',required=True)
    build = modes.add_parser('build')
    build.add_argument('source',type=Path)
    build.add_argument('output',type=Path)
    read = modes.add_parser('inspect')
    read.add_argument('part',type=Path)
    args = cli.parse_args()
    try:
        if args.operation=='build':
            report = write(args.source,args.output)
        else:
            design,report = inspect(load(args.part))
            report['resolved_graph'] = design.as_dict()
        print(json.dumps(report,indent=2,allow_nan=False))
    except (ValueError,TypeError,KeyError,IndexError,error,OSError,OverflowError) as exc:
        cli.error(str(exc))
