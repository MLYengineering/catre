"""K5.13 research case. K5.12 with the graphic attributes that native sketch elements carry.

Lines and the circle get a line attribute, points a point attribute, each beside the
general one. The values are the defaults that three producers of the public R21
population share. See formats/h101.md. CATIA has not opened the file.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import secrets
import time

from catre.body_modes import modes
from catre.foundation import prism_defaults
from catre.mounting_io import number, publish
from catre.preview import attach, stream
from catre.product import Identity
from catre.scope import need
from tools import k59
from tools.k511 import LINE_ID
from tools.k512 import PLATE

IDENTITY = Identity(1797670000, 39713, line_id=LINE_ID)


def build(radius=15, depth=10, uid=IDENTITY, *, bag=True, picture=True, visual=True):
    """Each addition can be switched off for a controlled comparison."""
    need(uid.line_id == LINE_ID, 'K5.13 requires the first-document identifier base')
    defaults = prism_defaults(PLATE[2]) if bag else ()
    raw, summary = k59.build(radius, depth, uid, mode_builder=modes, bag=defaults, visual=visual)
    if picture:
        raw = attach(raw, stream(*PLATE))
    summary.update(sha256=sha256(raw).hexdigest(), bytes=len(raw), bag_defaults=bool(bag),
                   preview=bool(picture), sketch_graphics=bool(visual), catia_tested=False)
    return raw, summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output', type=Path)
    cli.add_argument('--circle', type=number, nargs=2, metavar=('RADIUS', 'DEPTH'))
    args = cli.parse_args()
    if args.output.suffix.lower() != '.catpart':
        cli.error('Output filename must end in .CATPart')
    try:
        if args.circle is None:
            raw, summary = build()
        else:
            raw, summary = build(*args.circle, Identity(int(time.time()), 0x1000+secrets.randbelow(0xf000),
                                                        line_id=LINE_ID))
        publish(args.output, raw)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
