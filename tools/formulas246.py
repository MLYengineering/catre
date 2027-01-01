"""H-246. Formulas of a CATPart: what they compute, in which units, and what state they are in.

    python3 -m tools.formulas246 PART            each formula of a part with its number, and what does not agree

    value('#1_ /2 -0.0195', [('LENGTH', 200.0)], 'LENGTH')      80.5, the number CATIA stores
    signature(['LENGTH', 'Integer'], 'LENGTH')                  the text of the field `param`
    relations(raw)                                              one dict for each RelationExpFct

CATIA computes in metres and radians. A LENGTH is stored in mm and an ANGLE in degrees, so both are divided before and
multiplied after. A number without a unit next to a length is therefore in METRES. A writer should always put the unit.
"""
import argparse
import json
import math
from pathlib import Path
import re

UNITS = dict(mm=1e-3, cm=1e-2, m=1., deg=math.pi/180, rad=1., **{'in': .0254})
# Only what was seen in public parts and gives the stored number there, or the inverse of such a function.
FUNCTIONS = dict(sqrt=math.sqrt, sin=math.sin, cos=math.cos, tan=math.tan, asin=math.asin, acos=math.acos, atan=math.atan,
                 abs=abs, min=min, max=max)
SCALE = dict(LENGTH=1e-3, ANGLE=math.pi/180, Real=1., Integer=1.)
TOKEN = re.compile(r'\s*(?:#(\d+)_?|((?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|([A-Za-z]+)|(\*\*|[-+*/(),]))')
CLOSE = 1e-6


class Refused(ValueError):
    pass


def tokens(body):
    out, at = [], 0
    body = ' '.join(body.split())
    while at < len(body):
        m = TOKEN.match(body, at)
        if not m:
            raise Refused(f'not read: {body[at:at+12]!r}')
        place, number, word, sign = m.groups()
        out.append(('place', int(place)) if place else ('number', float(number)) if number else ('word', word) if word else ('sign', sign))
        at = m.end()
    return out+[('end', None)]


class Parser:
    """Sums, products, powers, signs, calls. A unit belongs to the number before it."""

    def __init__(self, body, inputs):
        self.tokens, self.at, self.inputs = tokens(body), 0, inputs

    def take(self, kind, value=None):
        k, v = self.tokens[self.at]
        if k == kind and (value is None or v in value):
            self.at += 1
            return v
        return None

    def need(self, sign):
        if self.take('sign', (sign,)) is None:
            raise Refused(f'{sign} is missing')

    def whole(self):
        out = self.sum()
        if self.tokens[self.at][0] != 'end':
            raise Refused(f'left over: {self.tokens[self.at][1]!r}')
        return out

    def sum(self):
        out = self.product()
        while sign := self.take('sign', '+-'):
            other = self.product()
            out = out+other if sign == '+' else out-other
        return out

    def product(self):
        out = self.signed()
        while sign := self.take('sign', ('*', '/')):
            other = self.signed()
            out = out*other if sign == '*' else out/other
        return out

    def signed(self):
        if sign := self.take('sign', '+-'):
            return -self.signed() if sign == '-' else self.signed()
        out = self.one()
        return out**self.signed() if self.take('sign', ('**',)) else out

    def one(self):
        kind, v = self.tokens[self.at]
        self.at += 1
        if kind == 'number':
            unit = self.take('word', UNITS)
            return v*UNITS[unit] if unit else v
        if kind == 'place':
            if not 1 <= v <= len(self.inputs):
                raise Refused(f'no input #{v}')
            return self.inputs[v-1]
        if kind == 'word' and v == 'PI':
            return math.pi
        if kind == 'word' and v in FUNCTIONS:
            self.need('(')
            found = [self.sum()]
            while self.take('sign', (',',)):
                found.append(self.sum())
            self.need(')')
            try:
                return FUNCTIONS[v](*found)
            except TypeError:
                raise Refused(f'{v} with {len(found)} values') from None
        if (kind, v) == ('sign', '('):
            out = self.sum()
            self.need(')')
            return out
        raise Refused(f'not known: {v!r}' if v else 'it ends too early')


def value(body, inputs, result):
    """The number CATIA stores. inputs [(kind, stored number)] in the order of `paramin`, result the kind of `paramout`."""
    for kind in [result]+[k for k, _ in inputs]:
        if kind not in SCALE:
            raise Refused(f'{kind} is no number that is known here')
    held = [(v-2**32 if kind == 'Integer' and v >= 2**31 else v)*SCALE[kind] for kind, v in inputs]
    try:
        out = Parser(body, held).whole()/SCALE[result]
    except (ZeroDivisionError, OverflowError) as why:
        raise Refused(str(why)) from None
    except ValueError as why:
        raise why if isinstance(why, Refused) else Refused(str(why)) from None
    if isinstance(out, complex):
        raise Refused('no real number')
    return math.trunc(out) if result == 'Integer' else out


def signature(kinds, result):
    return '('+','.join(f'#{i}_ :  #In {k}' for i, k in enumerate(kinds, 1))+f') : {result}\n'


def state(relation, result):
    """'settled', 'open' or 'mixed', from (marker of the input, whether the row is stale) of both rows."""
    pair = relation+result
    return 'settled' if pair == (0xf4, False, 0xd4, False) else 'open' if pair == (0xe4, True, 0xc4, True) else 'mixed'


def _rows(spec):
    from tools import rows187
    doc, out = rows187.Spec(spec), {}
    for i in range(len(doc.spans)):
        try:
            o, link, _, _ = doc.row(i)
        except (ValueError, IndexError, KeyError, UnicodeDecodeError):
            continue
        if not o.get('opaque'):
            out[o['serial']] = o, link['links']
    return out


def _field(o, name, what='value'):
    return next((f[what] for f in o['fields'] if f['name'] == name), None)


def relations(raw):
    """[{serial, on, state, body, inputs, result, stored, computed, findings}] for each RelationExpFct that holds a Formula."""
    from tools import recipes194, rows172
    rows, short = _rows(rows172.specification(raw)), {s: r.value for s, r in recipes194.rows_of(rows172.specification(raw))[0].items()}
    to = lambda links, name: [x for x in recipes194.many(links.get(name)) if isinstance(x, int)]
    out = []
    for serial, (o, links) in rows.items():
        if o['kind'] != 'RelationExpFct':
            continue
        held = {n: to(links, n) for n in ('paramin', 'paramout', 'expression', 'active')}
        if any(x not in rows for v in held.values() for x in v) or any(len(held[n]) != 1 for n in ('paramout', 'expression', 'active')):
            continue
        text, target = rows[held['expression'][0]][0], rows[held['paramout'][0]]
        if text['kind'] != 'Formula':
            continue
        kinds, goal = [rows[x][0]['kind'] for x in held['paramin']], target[0]['kind']
        one = dict(serial=serial, on=short[held['active'][0]] == 2, body=_field(text, 'body') or '', inputs=list(zip(kinds, (short[x] for x in held['paramin']))),
                   result=goal, stored=short[held['paramout'][0]], computed=None, findings=[])
        one['state'] = state((_field(o, 'paramin', 'marker'), bool(o['flag'] & 4)), (_field(target[0], 'Valby', 'marker'), bool(target[0]['flag'] & 4)))
        back = to(target[1], 'Valby')
        if one['on'] and back != [serial]:
            one['findings'].append('it is on, and its result does not name it in Valby')
        if (_field(text, 'param') or '').split() != signature(kinds, goal).split():
            one['findings'].append('`param` is not the signature of its inputs')
        try:
            one['computed'] = value(one['body'], one['inputs'], goal)
            if one['on'] and one['state'] == 'settled' and abs(one['computed']-one['stored']) > CLOSE*max(1, abs(one['stored'])):
                one['findings'].append('it is settled, and the stored number is another one')
        except (Refused, TypeError) as why:
            one['findings'].append(f'not computed: {why}')
        out.append(one)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('part', type=Path)
    for one in relations(parser.parse_args(argv).part.read_bytes()):
        print(json.dumps(one))


if __name__ == '__main__':
    main()
