"""The rules learned from public CATParts, for the program that reads and writes them (catre CAD).

    python3 -m tools.cad_rules pad            the rules of one operation of a plan, as JSON
    python3 -m tools.cad_rules list           all, one line each
    python3 -m tools.cad_rules page --write   the tables of docs/FOR-CAD.md from state/cad-rules.json

    from tools.cad_rules import rules
    for r in rules('chamfer'): r['field'], r['reads'], r['writes'], r['level'], r['designs']

state/cad-rules.json is the source. A rule says what CATIA was seen to write, not what it accepts.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD, PAGE = ROOT/'state/cad-rules.json', ROOT/'docs/FOR-CAD.md'
LEVELS = ('checked', 'counted', 'lead', 'open')
START, END = '<!-- {} from state/cad-rules.json -->', '<!-- end -->'


def record():
    return json.loads(RECORD.read_text(encoding='utf8'))


def rules(operation=None):
    """The rules of an operation, `pad` or `rectpattern`, with those that hold for any. All of them without a name."""
    return [r for r in record()['rules'] if operation is None or operation in r['operation'].split(', ') or r['operation'].startswith('any')]


def _seen(r):
    n = r['designs']
    text = 'not counted apart' if n is None else ' and '.join(map(str, n)) if isinstance(n, list) else str(n)
    return text+(f', {r["against"]} against' if r['against'] else '')


def _source(name):
    return f'[H-{name[1:]}](../formats/{name}.md)' if name.startswith('h') else '[#18](https://github.com/MLYengineering/catre/issues/18)'


def tables():
    """{name: lines} of the tables of the page."""
    j, out = record(), {}
    groups = {}
    for r in j['rules']:
        groups.setdefault(r['operation'], []).append(r)
    lines = []
    for operation, found in groups.items():
        lines += [f'### {operation}', '', '| Field | Reads as | Write | Level | Designs | Note |', '|---|---|---|---|---|---|']
        for r in found:
            call = f' `{r["call"]}`' if r.get('call') else ''
            lines.append(f'| {r["field"]} | {r["reads"] or "–"} | {r["writes"]} | **{r["level"]}** | {_seen(r)} | {_source(r["source"])}{call} |')
        lines.append('')
    out['rules'] = lines[:-1]
    out['lift'] = ['| The program refuses | What is known now | Rule |', '|---|---|---|']+[f'| {x["refusal"]} | {x["evidence"]} | `{x["rule"]}` |' for x in j['lift']]
    out['levels'] = ['| Level | Means |', '|---|---|']+[f'| **{k}** | {j["levels"][k]} |' for k in LEVELS]
    return out


def page(text):
    for name, lines in tables().items():
        start = START.format(name)
        i = text.index(start)+len(start)
        text = text[:i]+'\n'+'\n'.join(lines)+'\n'+text[text.index(END, i):]
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('what', help='an operation, list or page')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    if args.what == 'page':
        new = page(PAGE.read_text(encoding='utf8'))
        if args.write:
            PAGE.write_text(new, encoding='utf8')
        else:
            print(new)
    elif args.what == 'list':
        for r in rules():
            print(f'{r["level"]:8} {r["operation"]}: {r["field"]}. {r["reads"]}')
    else:
        print(json.dumps(rules(args.what), indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
