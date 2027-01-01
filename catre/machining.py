"""Numerical machining plans for prismatic parts. No retained B-rep or source dependency."""
from collections import Counter
from dataclasses import asdict, dataclass, replace
from math import dist, isfinite

from . import section_profile as sketch, step_frame, step_import as step
from .scope import need
from .crown_profile import Crown


@dataclass(frozen=True)
class Recess:
    section: tuple
    depth: float | None = None  # None cuts through the whole section
    top: bool = True


@dataclass(frozen=True)
class Bore:
    axis: int
    center: tuple              # position on the plane normal to axis
    diameter: float
    span: tuple | None = None  # actual interval for a cross drill


@dataclass(frozen=True)
class Slot:
    start: tuple
    end: tuple
    width: float


def _bore(bore, length):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    lo, hi = bore.span or (0, length)
    point = list(bore.center)
    point.insert(bore.axis, lo-.001)
    direction = [0, 0, 0]
    direction[bore.axis] = 1
    axis = gp_Ax2(gp_Pnt(*point), gp_Dir(*direction))
    return BRepPrimAPI_MakeCylinder(axis, bore.diameter/2, hi-lo+.002).Shape()


def _sub(part, tool):
    result = step._single(step._cut(part, tool))
    need(step._volume(part)[0] > step._volume(result)[0]+1e-8, 'empty machining cut')
    return result


def _topology(solid):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopAbs import TopAbs_FACE, TopAbs_WIRE, TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    def elements(shape, kind):
        it = TopExp_Explorer(shape, kind)
        while it.More():
            yield it.Current()
            it.Next()

    result = Counter()
    for face in elements(solid, TopAbs_FACE):
        kind = BRepAdaptor_Surface(TopoDS.Face_s(face)).GetType().name
        loops = tuple(sorted(sum(1 for _ in elements(w, TopAbs_EDGE)) for w in elements(face, TopAbs_WIRE)))
        result[kind, loops] += 1
    return result


def compare(source, target):
    """Check mass and material in the original pose, including residual faces."""
    volume, center = step._volume(source)
    rebuilt, centroid = step._volume(target)
    tolerance = max(1e-6, volume*1e-10)
    need(isfinite(volume) and volume > 0 and abs(volume-rebuilt) <= tolerance, 'material volume mismatch')
    need(step._same(center, centroid) and step._same(step._bounds(source), step._bounds(target)),
         'centroid or stock mismatch')
    missing, extra = step._residual(source, target), step._residual(target, source)
    need(missing+extra <= tolerance, 'material difference')
    return dict(volume_mm3=volume, centroid_mm=center, symmetric_difference_mm3=missing+extra,
                volume_tolerance_mm3=tolerance)


@dataclass(frozen=True)
class Plan:
    length: float
    section: tuple | Crown
    recesses: tuple
    bores: tuple
    slots: tuple
    pose: tuple

    def _polygons(self):
        # Profile zero is reserved for the pad. A crown has its own drivers.
        outer = () if isinstance(self.section, Crown) else self.section
        return (outer, *(c.section for c in self.recesses))

    def _rounds(self):
        # Concentric arcs on parallel walls define one bend. For a change
        # of its inside radius, move both tangencies and preserve thickness.
        groups = {}
        sections = self._polygons()
        for j, section in enumerate(sections):
            for i, corner in enumerate(section):
                if corner.radius:
                    center = sketch.tangent(section, i)[3]
                    groups.setdefault(tuple(round(x, 6) for x in center), []).append((j, i, corner.radius))
        # A radius edit moves the centre but leaves the virtual corners fixed.
        def identity(group):
            return sorted((sections[j][i].xy, j) for j, i, _ in group)
        return [sorted(group, key=lambda a: a[2]) for group in sorted(groups.values(), key=identity)]

    def drivers(self):
        result = {f'round{i}.radius': g[0][2] for i, g in enumerate(self._rounds(), 1)}
        if isinstance(self.section, Crown):
            result.update(self.section.drivers())
        for i, pocket in enumerate(self.recesses, 1):
            if pocket.depth is not None:
                result[f'pocket{i}.depth'] = pocket.depth
        result.update({f'bore{i}.diameter': b.diameter for i, b in enumerate(self.bores, 1)})
        result.update({f'slot{i}.width': s.width for i, s in enumerate(self.slots, 1)})
        return result

    def tree(self):
        pad = dict(length=self.length)
        if isinstance(self.section, Crown):
            pad['crown'] = asdict(self.section)
        else:
            pad['corners'] = [asdict(c) for c in self.section]
        return dict(dimensions_mm=self.drivers(), pad=pad,
                    pockets=[asdict(c) for c in self.recesses], bores=[asdict(b) for b in self.bores],
                    slots=[asdict(s) for s in self.slots], local_to_source_mm=self.pose,
                    round_groups=[dict(driver=f'round{i}.radius',
                                       members=[dict(profile=j, corner=k, radius=r) for j, k, r in group])
                                  for i, group in enumerate(self._rounds(), 1)],
                    history_inferred=True, catpart_written=False, native_edit_verified=False)

    def local(self):
        outline = self.section.outline() if isinstance(self.section, Crown) else sketch.outline(self.section)
        solid = sketch.prism(outline, 0, self.length)
        for pocket in self.recesses:
            if pocket.depth is None:
                z, h = -.001, self.length+.002
            else:
                need(.001 < pocket.depth < self.length-.001, 'pocket breaches stock')
                z, h = (self.length-pocket.depth if pocket.top else -.001), pocket.depth+.001
            solid = _sub(solid, sketch.prism(sketch.outline(pocket.section), z, h))
        for slot in self.slots:
            outline = sketch.capsule(slot.start, slot.end, slot.width/2)
            solid = _sub(solid, sketch.prism(outline, -.001, self.length+.002))
        for bore in self.bores:
            solid = _sub(solid, _bore(bore, self.length))
        return solid

    def solid(self):
        from OCP.gp import gp_Trsf
        pose = gp_Trsf()
        pose.SetValues(*(item for row in self.pose for item in row))
        return step_frame.transform(self.local(), pose)

    def edit(self, changes):
        """One joint edit. Driver numbers refer to the unmodified plan."""
        values = self.drivers()
        need(changes and set(changes) <= values.keys(), 'unknown machining dimension')
        for k, v in changes.items():
            need(type(v) in (float, int) and isfinite(v) and .001 < v <= 100000 and v != values[k],
                 'invalid or unchanged dimension')
        values.update(changes)
        sections = [list(s) for s in self._polygons()]
        for i, group in enumerate(self._rounds(), 1):
            inner = values[f'round{i}.radius']
            for j, k, radius in group:
                sections[j][k] = replace(sections[j][k], radius=inner + (radius-group[0][2]))
            centers = [sketch.tangent(sections[j], k)[3] for j, k, _ in group]
            need(all(dist(p, centers[0]) < sketch.EPS for p in centers), 'bend lost its common center')
        outer = tuple(sections[0])
        if isinstance(self.section, Crown):
            edits = {k: changes[k] for k in self.section.drivers() if k in changes}
            outer = self.section.edit(edits) if edits else self.section
        updated = replace(self, section=outer,
                          recesses=tuple(replace(p, section=tuple(sections[i]), depth=values.get(f'pocket{i}.depth'))
                                         for i, p in enumerate(self.recesses, 1)),
                          bores=tuple(replace(b, diameter=values[f'bore{i}.diameter'])
                                      for i, b in enumerate(self.bores, 1)),
                          slots=tuple(replace(s, width=values[f'slot{i}.width'])
                                      for i, s in enumerate(self.slots, 1)))
        need(updated.drivers() == values, 'edit changes dimension identities')
        need(_topology(self.local()) == _topology(updated.local()), 'changed face or intersection topology')
        return updated

    def step_bytes(self):
        from .step_export import _write
        body = self.solid()
        data = _write(body)
        return data, compare(body, step._load_step(data))


def read(path):
    from .section_reader import recognize
    return recognize(step.read_solid(path))


def convert(source, destination=None, *, changes=None):
    """Return a dimensioned tree. Only publish a verified neutral STEP on request."""
    from pathlib import Path
    from . import step_export

    if destination is not None:
        step_export.check_destination(Path(destination))
    plan, original = read(source)
    result = plan.edit(changes) if changes else plan
    data, checked = result.step_bytes()
    report = dict(result.tree(), original=original, rebuilt=checked,
                  original_dimensions_mm=plan.drivers(), step_written=destination is not None)
    if destination is not None:
        step_export.publish(Path(destination), data)
    return report
