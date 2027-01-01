"""Names of faces in the rows `BrpLocation`, as parts first written long ago keep them (found in H-199).

These are short rows: tools.rows187 reads their start and skips the rest, so a program stops at "a short row". They say
what a ShortBrpLocation says, maker, key and the names it is made of, in other bytes.

    from tools import early_names, rows187
    doc = rows187.Spec(spec)
    found = [doc.row(i)[:2] for i in range(len(doc.spans))]
    for o, link in early_names.rows(found, doc.data): ...      # ShortBrpLocation rows with the same serials

    o['fields'] is one field `_Label`, link['links'] is `_SpecList`, as tools.names190 and native rows have them.
    names190.Part([r for r in found if not r[0].get('opaque')]+early_names.rows(found, doc.data), past)

For reading only. The rows are not in the file in this form. What is not understood stays a short row.

    python3 -m tools.early_names PART       the names, and how many short rows are left
"""
import argparse
from pathlib import Path
import re

from tools import names190

EARLY = re.compile(rb'\x81\x81\x81\x81[\x85-\xd0]([\x81-\xd0])\x81\x81\x81(.*?)\x81\x20\xdd\x00\x81', re.S)
DEEP = 30                                                    # names within names


def early(obj, links):
    """(owner, maker, key, children) of a BrpLocation, the name of a face as parts first written long ago keep it, or None.

    The object holds the key as text, each letter 0x81 above its code and its length in front. The links hold the owner,
    the maker and the names this one is made of. A ShortBrpLocation says the same in one text and one list."""
    m = EARLY.search(obj)
    if m and m[1][0]-0x81 == len(m[2]):
        key = bytes(b-0x81 for b in m[2]).decode('latin1')
    elif b'\x81'*6+b'\x20\xdd\x00\x81' in obj:
        key = None
    else:
        return None

    def number(at):
        b = links[at]
        if 0x81 <= b <= 0xd0:
            return b-0x81, at+1
        if 0xd1 <= b <= 0xe0:
            return (b-0xd1)*256+links[at+1], at+2
        raise ValueError
    try:
        at = 6+(links[6] == 0x10)                            # R17 has no such byte
        at += links[at] == 0xfe
        owner, at = number(at)
        if links[at] != 0x82:
            return None
        for wide in ((a, b) for a in (1, 5, 2) for b in (1, 5, 2)):         # two words name the list and the kind
            try:
                q = at+1+sum(wide)
                if links[q] != 0x82:
                    continue
                maker, q = number(q+1)
                count, q = links[q]-0x81, q+1
                kids = []
                for _ in range(count):
                    k, q = number(q)
                    kids.append(k)
                if count >= 0 and links[q:] == b'\x06':
                    return owner, maker, key, kids
            except (ValueError, IndexError):
                pass
    except (ValueError, IndexError):
        pass
    return None


def trees(found, data):
    """{serial: (owner, tree)} of all such rows that read, the tree as in names190."""
    held = {}
    for o, link in found:
        if o.get('opaque') and 'BrpLocation' in (o['kind'], o['role']) or o.get('opaque') and o['role'] == 'CATEarlySpecBrpLocation':
            got = early(data[slice(*o['frames'][0])], data[slice(*link['frames'][0])])
            if got:
                held[o['serial']] = got

    def tree(s, deep=0):
        if s not in held or deep > DEEP:
            raise LookupError(s)
        _, maker, key, kids = held[s]
        return ('E', maker, key, *(tree(k, deep+1) for k in kids))
    out = {}
    for s, (owner, *_) in held.items():
        try:
            out[s] = owner, tree(s)
        except LookupError:                                  # one of the names it is made of does not read
            pass
    return out


def rows(found, data):
    """Rows of kind ShortBrpLocation with the serials of those that read."""
    out = []
    for s, (owner, tree) in trees(found, data).items():
        label, makers = names190.text(tree)
        out.append((dict(serial=s, kind='ShortBrpLocation', role='BrpLocation', fields=[dict(name='_Label', value=label.encode() if isinstance(label, str) else label)]),
                    dict(owner=owner, links={'_SpecList': list(makers)})))
    return out


def main(argv=None):
    from tools import recipes194, rows187
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('part', type=Path)
    doc = rows187.Spec(recipes194.spec_of(parser.parse_args(argv).part.read_bytes()))
    found = [doc.row(i)[:2] for i in range(len(doc.spans))]
    kind = {o['serial']: o['kind'] for o, _ in found}
    made = trees(found, doc.data)
    for s, (owner, tree) in sorted(made.items()):
        label, makers = names190.text(tree)
        print(s, 'in', owner, kind.get(owner), label, [f'{m} {kind.get(m)}' for m in makers])
    print(len(made), 'read,', sum(bool(o.get('opaque')) for o, _ in found)-len(made), 'short rows left')


if __name__ == '__main__':
    main()
