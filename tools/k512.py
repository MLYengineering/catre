"""K5.12 research case. K5.11 with a preview stream and the Pad defaults of a native bag.

Both additions follow rules of the public native population. See formats/h099.md.
CATIA has not opened the file.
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

PLATE = (140, 80, 16)
IDENTITY = Identity(1797670000, 39712, line_id=LINE_ID)


def build(radius=15, depth=10, uid=IDENTITY, *, bag=True, picture=True):
    """The two additions can be switched off one at a time for a controlled comparison."""
    need(uid.line_id == LINE_ID, 'K5.12 requires the first-document identifier base')
    defaults = prism_defaults(PLATE[2]) if bag else ()
    raw, summary = k59.build(radius, depth, uid, mode_builder=modes, bag=defaults)
    if picture:
        raw = attach(raw, stream(*PLATE))
    summary.update(sha256=sha256(raw).hexdigest(), bytes=len(raw), bag_defaults=bool(bag),
                   preview=bool(picture), catia_tested=False)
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
