"""Read-only specification evidence. All offsets are relative to CATPrtCont."""
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache

from .spec_stream import TYPES, descriptor
from .synchro import INPUT, OUTPUT, SYNCED


@lru_cache(maxsize=1)
def _known_types():
    names = defaultdict(list)
    for name in TYPES:
        names[descriptor(name)[6:52]].append(name)
    return {key: values[0] for key, values in names.items() if len(values) == 1}


def legacy_kind(desc: bytes) -> str | None:
    """Only an exact, unambiguous 46-byte match to a known R21 descriptor."""
    return _known_types().get(desc)


@dataclass(frozen=True, slots=True)
class Scalar:
    """A compact number has a value but no binary64 payload offset."""
    kind: str
    value: float | None
    offset: int | None


@dataclass(frozen=True, slots=True)
class Node:
    """One object in [start, end). An unknown kind or owner stays absent."""
    serial: int
    kind: str | None
    role: str
    owner: int | None
    start: int
    end: int
    stale: bool | None
    scalar: Scalar | None = None
    opaque: bool = False
    recovered: bool = False


@dataclass(frozen=True, slots=True)
class Reference:
    """One typed field. Offset addresses its marker. Targets are local serials."""
    source: int
    field: str
    targets: tuple[int, ...]
    marker: int
    type: int
    offset: int
    resolution: str
    stored_only: bool = False
    conflict: bool = False

    @property
    def synchronized(self) -> bool:
        return bool(self.marker & SYNCED) and not self.stored_only and not self.conflict


@dataclass(frozen=True, slots=True)
class Impact:
    """Reachability through known synchronized fields. Never a write plan."""
    objects: tuple[int, ...]
    fields: tuple[Reference, ...]


@dataclass(frozen=True, slots=True)
class Graph:
    """One specification, in stream order. Serials are local to this snapshot."""
    dialect: str
    version: int
    nodes: tuple[Node, ...]
    references: tuple[Reference, ...]

    def node(self, serial: int) -> Node:
        for node in self.nodes:
            if node.serial == serial:
                return node
        raise KeyError(serial)

    def lineage(self, serial: int) -> tuple[Node, ...]:
        """Self first, then the recorded owners. Stop at an absent owner."""
        index = {n.serial: n for n in self.nodes}
        path = {}
        while serial is not None:
            if serial in path:
                raise ValueError('cyclic ownership')
            node = index[serial]
            path[serial] = node
            serial = node.owner
        return tuple(path.values())

    def users(self, serial: int, *, include_stored: bool = False) -> tuple[Reference, ...]:
        """Fields pointing at a local object. E9 slots are opt-in."""
        self.node(serial)
        return tuple(r for r in self.references if (include_stored or not r.stored_only)
                     and serial in r.targets)

    def dimensions(self, *, under: str | None = None, include_compact: bool = False,
                   include_unset: bool = False) -> tuple[Node, ...]:
        """Stored LENGTH and ANGLE objects, optionally below an exact owner kind.

        The original query selects binary64 slots. Set include_compact for
        all numbers. The old include_unset flag still includes compact slots.
        Follow ownership, not consumers. For example, a Pocket can use
        a profile whose radius belongs to a separately owned sketch.
        """
        allowed = None
        if under is not None:
            children = defaultdict(list)
            for n in self.nodes:
                children[n.owner].append(n.serial)
            allowed = set()
            queue = deque(n.serial for n in self.nodes if n.kind == under)
            while queue:
                for child in children[queue.popleft()]:
                    if child not in allowed:
                        allowed.add(child)
                        queue.append(child)
        return tuple(n for n in self.nodes if n.scalar and
                     (include_unset or include_compact or n.scalar.offset is not None) and
                     (allowed is None or n.serial in allowed))

    def impact(self, serial: int) -> Impact:
        """Trace H-102 on resolved synchronized fields only, including output chains.

        An input makes its source stale. An output of a stale source
        changes its targets without automatically making those targets stale.
        """
        self.node(serial)
        inputs, outputs = defaultdict(list), defaultdict(list)
        for ref in self.references:
            if ref.synchronized and ref.targets:
                if ref.marker & INPUT:
                    for target in ref.targets:
                        inputs[target].append(ref)
                elif ref.marker & OUTPUT:
                    outputs[ref.source].append(ref)
        queue, seen, stale, sites = deque([serial]), set(), set(), set()
        while queue:
            changed = queue.popleft()
            if changed in seen:
                continue
            seen.add(changed)
            for ref in inputs[changed]:
                sites.add(ref.offset)
                if ref.source in stale:
                    continue
                stale.add(ref.source)
                queue.append(ref.source)
                for out in outputs[ref.source]:
                    sites.add(out.offset)
                    queue.extend(out.targets)
        return Impact(tuple(sorted(stale)), tuple(r for r in self.references if r.offset in sites))

    def summary(self) -> dict:
        return dict(dialect=self.dialect, version=self.version, objects=len(self.nodes),
                    typed=sum(n.kind is not None for n in self.nodes),
                    scalars=sum(n.scalar is not None for n in self.nodes),
                    values=sum(n.scalar is not None and n.scalar.value is not None for n in self.nodes),
                    compact_values=sum(n.scalar is not None and n.scalar.value is not None
                                       and n.scalar.offset is None for n in self.nodes),
                    opaque=sum(n.opaque for n in self.nodes), recovered=sum(n.recovered for n in self.nodes),
                    references=len(self.references),
                    stored_only=sum(r.stored_only for r in self.references),
                    conflicts=sum(r.conflict for r in self.references),
                    zero_operand=sum(r.resolution == 'zero_operand' for r in self.references),
                    empty_lists=sum(r.resolution == 'empty_list' for r in self.references),
                    unresolved=sum(r.resolution == 'unresolved' for r in self.references))
