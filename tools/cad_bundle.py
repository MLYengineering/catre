"""The Python files that catre CAD runs in the browser, as one archive.

    python3 -m tools.cad_bundle            write docs/cad/py/catre.zip
    python3 -m tools.cad_bundle --check    fail if the archive is behind the checkout

The list is every module of catre plus what catre.studio reaches in tools. The archive
is the same bytes for the same files.
"""
import ast
from io import BytesIO
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT/'docs/cad/py/catre.zip'
PACKAGES = ('catre', 'tools', 'examples')
DATA = ('state/h098_rules.json', 'state/h176.json', 'state/h188.json', 'state/h194.json', 'state/h192.json', 'state/h212.json', 'state/h224.json')     # read by tools.editor156, catre.structure_check, tools.import247, tools.native212 and tools.plane224


def reached(start='catre.studio'):
    """Every module of this repository that `start` imports, at the top or inside a function."""
    found, todo = {}, [start]
    while todo:
        name = todo.pop()
        path = ROOT/Path(*name.split('.'))
        path = path/'__init__.py' if path.is_dir() else path.with_suffix('.py')
        if name in found or not path.exists():
            continue
        found[name] = path
        package = name if path.name == '__init__.py' else name.rpartition('.')[0]
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                parts = package.split('.')[:len(package.split('.'))-node.level+1] if node.level else []
                base = '.'.join(parts+([node.module] if node.module else []))
                names = [base]+[f'{base}.{a.name}' for a in node.names]
            else:
                continue
            todo += [n for n in names if n.split('.')[0] in PACKAGES]
    return sorted(set(found.values()))


def build():
    out = BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for path in [*reached(), *(ROOT/name for name in DATA)]:
            z.writestr(zipfile.ZipInfo(path.relative_to(ROOT).as_posix(), (1980, 1, 1, 0, 0, 0)),
                       path.read_text(encoding='utf-8'), zipfile.ZIP_DEFLATED, 9)
    return out.getvalue()


def contents(raw):
    with zipfile.ZipFile(BytesIO(raw)) as z:
        return {n: z.read(n) for n in z.namelist()}


def main(argv=None):
    if '--check' in (sys.argv[1:] if argv is None else argv):
        ok = TARGET.exists() and contents(TARGET.read_bytes()) == contents(build())
        print('catre.zip is current' if ok else 'catre.zip is behind the checkout: run python3 -m tools.cad_bundle')
        return not ok
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes(build())
    print(f'{TARGET.relative_to(ROOT)}: {len(contents(TARGET.read_bytes()))} files, {TARGET.stat().st_size} bytes')


if __name__ == '__main__':
    sys.exit(main())
