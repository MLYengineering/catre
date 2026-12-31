"""Neutral Pad and through-Hole plans independent of the R21 writer's slot limit."""
from dataclasses import dataclass, replace
from math import hypot, isfinite, pi

from . import generator, step_export, step_frame, step_import as step
from .scope import need


@dataclass(frozen=True)
class Plan:
    width: float
    length: float
    height: float
    holes: tuple[tuple[float, float, float], ...]

    def __post_init__(self):
        need(type(self.holes) is tuple and 1 <= len(self.holes) <= 64, 'expected 1 to 64 through Holes')
        need(all(isfinite(v) and v > 0 for v in (self.width, self.length, self.height)), 'invalid Pad')
        for i, hole in enumerate(self.holes):
            need(type(hole) is tuple and len(hole) == 3 and all(map(isfinite, hole)), 'invalid Hole')
            x, y, d = hole
            need(d > 0 and 2*abs(x)+d < self.width and 2*abs(y)+d < self.length, 'Hole touches stock edge')
            need(all(2*hypot(x-u, y-v) > d+e for u, v, e in self.holes[:i]), 'Holes touch or overlap')

    def with_diameter(self, number, mm):
        """One-based identification is stable across diameter changes."""
        need(type(number) is int and 1 <= number <= len(self.holes), 'unknown Hole')
        cuts = list(self.holes)
        x, y, _ = cuts[number-1]
        cuts[number-1] = (x, y, mm)
        return replace(self, holes=tuple(cuts))

    def as_design(self):
        """Enter the R21 writer only if the entire plan fits. Never drop a Hole."""
        need(len(self.holes) <= 3, 'R21 writer limited to three Holes')
        plan = generator.pad(self.width, self.length, self.height)
        for n, (x, y, d) in enumerate(self.holes, 1):
            add = plan.hole if x and y else plan.axis_hole
            plan = add(x, y, d, number=n)
        return plan

    def _solid(self):
        return step._primitives(dict(width=self.width, length=self.length, height=self.height, pocket=None),
                                self.holes)

    def verify(self, source):
        measured = step._compare(source, self._solid(), *step._faces(source), step._bounds(source))
        expected = self.height*(self.width*self.length-pi*sum(d*d for _, _, d in self.holes)/4)
        need(abs(measured['volume_mm3']-expected) <= measured['volume_tolerance_mm3'], 'wrong drill volume')
        return measured

    def step_bytes(self):
        """A neutral local-frame STEP and the measurements from re-reading it."""
        raw = step_export._write(self._solid())
        return raw, self.verify(step._load_step(raw))

    def tree(self):
        return [dict(kind='Pad', width=self.width, length=self.length, height=self.height),
                *(dict(kind='Hole', number=n, x=x, y=y, diameter=d, extent='through')
                  for n, (x, y, d) in enumerate(self.holes, 1))]


def read(path):
    """Infer a plate with only full through Holes and verify its original pose."""
    solid = step.read_solid(path)
    placement = next(step_frame.placements(solid))
    local = step_frame.transform(solid, placement)
    a, b, _, x, y, height = step._bounds(local)
    planes, walls, _ = step._faces(local)
    need(len(planes) == 6 and walls and all(step._same((lo, hi), (0, height)) for *_, lo, hi in walls),
         'expected rectangular stock and through Holes only')
    plan = Plan(round(x-a, 9), round(y-b, 9), round(height, 9),
                tuple((x, y, 2*r) for x, y, r, _, _ in walls))
    comparison = plan.verify(local)
    inverse = placement.Inverted()
    rebuilt = step_frame.transform(plan._solid(), inverse)
    delta = step._residual(solid, rebuilt)+step._residual(rebuilt, solid)
    need(delta <= comparison['volume_tolerance_mm3'], 'drill plan placement mismatch')
    comparison.update(local_to_source_mm=step_frame.matrix(inverse), restored_difference_mm3=delta)
    return plan, comparison
