"""H-165. Check fixed-width pending edits against their unedited OSMX source.

Shares catalog, frame, dictionary, compact integer and relationship readers.
Does not use the writer's field scan, flag locator, propagation or verifier.
"""
from collections import defaultdict, deque
from dataclasses import dataclass

from catre.graph import header_id, tables
from catre.scope import need
from catre.sections import end_of, section
from catre.synchro import links
from tools import profile98, records165, scalar165


def records(data):
    """Select by paired object and relationship frame boundaries."""
    (start, stop, words), = tables(data)
    blocks = []
    pos = data.find(b'|\x04', start, stop)
    while pos >= 0:
        if data[pos+6:pos+8] == b'|\x05':
            try:
                rows, _ = section(data, pos, stop, words)
            except (IndexError, ValueError):
                pass
            else:
                blocks.append(rows)
        pos = data.find(b'|\x04', pos+1, stop)
    block, = blocks
    rows = {r.serial: r for r in block}
    need(rows and len(rows) == len(block), 'empty or duplicate object')
    return rows, words


def targets(link, associations):
    """Resolve serials and lists through each named result at most once."""
    visited = set()
    while isinstance(link, tuple):
        if link in visited:
            raise ValueError('cyclic result')
        visited.add(link)
        serial, key = link
        link = associations.get(serial, {}).get(key)
        if link is None:
            return None
    return set(link) if isinstance(link, list) else {link}


@dataclass(frozen=True)
class Mask:
    markers: frozenset
    flags: frozenset


class Source:
    """Reverse dependency index, built once without an edited file."""

    def __init__(self, raw):
        self.raw = raw
        catalog, _ = profile98.catalog(raw)

        def stream(kind):
            payload, = [e['payload'] for e in catalog if e['type'] == kind]
            need(payload and raw.count(payload) == 1, 'non-unique stream')
            return payload, raw.index(payload)

        self.spec, self.base = stream('CATPrtCont')
        product, pos = stream('CATProdCont')
        need(pos+len(product) <= self.base or self.base+len(self.spec) <= pos, 'overlapping streams')
        nodes, dictionary = records(product)
        node, = [r for r in nodes.values() if r.kind == 'ASMPRODUCT']
        self.product = pos + records165.flag(product, node)
        need(not raw[self.product] & 4, 'product already pending')
        self.rows, self.words = records(self.spec)
        ids = scalar165.identifiers(self.spec, self.rows, self.words)
        product_id = scalar165.identifiers(product, {node.serial: node}, dictionary)[node.serial]
        self.reserved = {0, 0xffffffff, product_id, *ids.values()}
        by_id = defaultdict(set)
        for serial, ident in ids.items():
            by_id[ident].add(serial)

        self.flags = {}
        associations = {}
        for i, row in self.rows.items():
            if self.spec[row.offset+6] == 3 or row.kind == 'CATCatalogManager':
                continue
            self.flags[i] = records165.flag(self.spec, row)
            try:
                associations[i] = links(row, self.words)
            except (IndexError, ValueError):
                continue  # Opaque, distinct from a readable row with no such field.

        self.users, self.outputs = defaultdict(list), defaultdict(list)
        self.indirect, self.opaque, self.ambiguous = set(), set(), set()
        for i in self.flags:
            for ref in records165.references(self.spec, self.rows[i], self.words):
                if not ref.marker & 16 or not ref.marker & 12:
                    continue
                link = associations.get(i, {}).get(ref.name)
                found = targets(link, associations) if link is not None else set()
                if found is None or link is None:
                    matching = by_id.get(ref.operand, set())
                    if found is None:
                        self.indirect.add(ref.offset)
                        if len(matching) > 1:
                            self.ambiguous.add(ref.offset)
                        found = matching
                    elif len(matching) == 1 and (i not in associations or not matching <= associations.keys()):
                        self.opaque.add(ref.offset)
                        found = matching
                if ref.marker & 4:
                    for j in found:
                        self.users[j].append((i, ref.offset))
                else:
                    self.outputs[i].append((found, ref.offset))

    def predict(self, driver, *, omit=frozenset()):
        """Follow subscribers from the changed value. Only stale owners produce outputs."""
        queue, seen, stale, markers = deque([driver]), set(), set(), set()
        while queue:
            changed = queue.popleft()
            if changed in seen:
                continue
            seen.add(changed)
            for owner, pos in self.users.get(changed, ()):
                if pos in omit:
                    continue
                markers.add(pos)
                if owner in stale:
                    continue
                stale.add(owner)
                queue.append(owner)
                for results, out in self.outputs.get(owner, ()):
                    markers.add(out)
                    if out not in omit:
                        queue.extend(results)
        return Mask(frozenset(markers), frozenset(self.flags[i] for i in stale))

    def check_scalars(self, made, values):
        """Check each typed value, tick and ID, including collisions within the batch."""
        need(values, 'empty request')
        need(len(made) == len(self.raw), 'size changed')
        edited = made[self.base:self.base+len(self.spec)]
        reserved, patch = set(self.reserved), {}
        for driver, value in values.items():
            row = self.rows[driver]
            need(row.kind in ('LENGTH', 'ANGLE'), 'not a scalar')
            delta = scalar165.check_scalar(self.spec, edited, row, self.words, value, reserved)
            need(patch.keys().isdisjoint(delta), 'overlapping scalar edits')
            patch.update(delta)
            reserved.add(scalar165.identifiers(edited, {driver: row}, self.words)[driver])
            # Even in follow mode an extended mask cannot change the value trailer.
            stop = max(delta) + 1
            need(edited[stop:row.end] == self.spec[stop:row.end], 'scalar trailer')
        return patch

    def check_many(self, made, values):
        """Independently predict the union of each driver's propagation and check all bytes."""
        patch = self.check_scalars(made, values)
        roots = {self.flags[i] for i in self.flags if self.rows[i].kind == 'MechanicalPart'}
        markers, flags = set(), set()
        for driver in values:
            path = self.predict(driver)
            need(roots & path.flags, 'no propagation to part')
            markers.update(path.markers)
            flags.update(path.flags)
        mask = Mask(frozenset(markers), frozenset(flags))
        need(not mask.markers & self.ambiguous, 'ambiguous indirect reference')
        expected = bytearray(self.raw)
        for pos in mask.markers:
            expected[self.base+pos] &= ~16
        for pos in mask.flags:
            need(not self.spec[pos] & 4, 'object already stale')
            expected[self.base+pos] |= 4
        expected[self.product] |= 4
        for pos, byte in patch.items():
            need(pos not in mask.markers and pos not in mask.flags, 'overlapping change')
            expected[self.base+pos] = byte
        need(expected == made, 'unexpected byte or missing change')
        return mask

    def check(self, made, driver, value):
        """Verify one edit and describe which link evidence it needed."""
        mask = self.check_many(made, {driver: value})
        row = self.rows[driver]
        roots = {self.flags[i] for i in self.flags if self.rows[i].kind == 'MechanicalPart'}
        edited = made[self.base:self.base+len(self.spec)]
        start = self.flags[driver]-1
        stop = end_of(self.spec, start-6, row.end, 6)
        try:
            old = header_id(self.spec[start:stop], self.words, extended=True)
            new = header_id(edited[start:stop], self.words, extended=True)
        except ValueError:
            general = False
        else:
            need(old != new and new not in self.reserved, 'general identifier disagreement')
            general = True
        explicit = self.predict(driver, omit=self.indirect | self.opaque)
        return dict(markers=len(mask.markers), flags=len(mask.flags),
                    extra_ordinal=bool(self.spec[self.flags[driver]] & 8),
                    general_id=general,
                    indirect_needed=mask != self.predict(driver, omit=self.indirect),
                    opaque_needed=mask != self.predict(driver, omit=self.opaque),
                    explicit_root=bool(roots & explicit.flags),
                    explicit_links_suffice=mask == explicit)


def main(argv=None):
    """Audit a delivered copy without importing or calling the editor."""
    import argparse
    import json
    from pathlib import Path
    import struct

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path)
    parser.add_argument('edited', type=Path)
    parser.add_argument('serial', type=int, help='requested parameter serial in the original')
    parser.add_argument('value', type=float, help='requested stored number, as supplied to editor156')
    args = parser.parse_args(argv)
    try:
        source = Source(args.original.read_bytes())
        result = source.check(args.edited.read_bytes(), args.serial, args.value)
    except (ValueError, KeyError, IndexError, TypeError, OSError, struct.error):
        print(json.dumps(dict(confirmed=False, catia_tested=False)))
        return 1
    print(json.dumps(dict(confirmed=True, catia_tested=False, **result), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
