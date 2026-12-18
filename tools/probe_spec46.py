"""Compare the pinned catpart-parser spec_tree scanner against two synthetic files.

Run with python -I -S, passing an already reviewed local spec_tree.py, the
K5.9 reference and the H-046 D36 file. No download or package installation.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import types
import sys

SCANNER = 'f354c93e32c69da3bc41ec1a0aaf18a653ee73798f845cb731cb9e53c531f787'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scanner', type=Path)
    parser.add_argument('original', type=Path)
    parser.add_argument('edited', type=Path)
    args = parser.parse_args()
    source = args.scanner.read_bytes()
    if sha256(source).hexdigest() != SCANNER:
        parser.error('expected the exact reviewed spec_tree.py from a3aa42e3')
    scan = types.ModuleType('spec_tree')
    sys.modules[scan.__name__] = scan
    exec(compile(source, 'spec_tree.py', 'exec'), scan.__dict__)

    def count(raw):
        items = scan.scan_spec_tree(raw).items
        return dict(items=len(items), parameters=sum(i.kind == scan.KIND_PARAMETER for i in items))

    control = b'\xfe\x07Radius\xe6'+struct.pack('<d', 15)
    result = dict(scanner_sha256=SCANNER, control=count(control), samples=[])
    for path in (args.original, args.edited):
        data = path.read_bytes()
        if len(data) != 60818 or data[5127:5131] != b'OSMX':
            parser.error('comparison coordinates apply only to this fixture pair')
        # Known coordinates from H-046, deliberately not a discovery algorithm.
        observed = [scan.find_value(data, start, start+9) for start in (14022, 15714)]
        result['samples'].append(dict(sha256=sha256(data).hexdigest(), whole=count(data),
                                      spec=count(data[5127:20471]), known_sites=observed))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
