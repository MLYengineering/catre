"""One interface over what catre can do with a CATPart: open, list, change, create.

    from catre import universal

    part = universal.open('Plate.CATPart')
    for p in part.parameters:
        print(p.name, p.value, p.unit, p.routes)
    part.set(r'Part1\\PartBody\\Pad_Block\\FirstLimit\\Length', 20)
    part.feature('Pocket_Circle').depth = 12
    report = part.save('Plate-edited.CATPart')

    fresh = universal.new('K5.13', pocket_radius=18, pocket_depth=12)
    fresh.save('New.CATPart')

Nothing is decoded here. The module joins the readers and writers of this
repository and chooses, for each change, the strongest route that exists:

  regenerate   catre.editor rebuilds specification, solid and display. The
               file is complete and up to date. Only for the generated
               families of this checkout.
  pending      the value is written and the edit is marked as pending. The
               solid and the display stay as they were. CATIA rebuilds at
               Update. For any part that the readers follow.

Every report names the route of each change and says how far the evidence
for that route goes. See docs/UNIVERSAL.md.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 64*1024*1024
RELEASE = re.compile(rb'V5R(\d+)SP(\d+)')

# What stands behind each route. Words, because the routes are not equally proven.
EVIDENCE = {
    'regenerate': dict(
        writes='specification, solid and display, all rebuilt',
        offline='the new file is read again and the edit is reversed to the exact input',
        native='31 of 32 such edits were confirmed by CATIA V5R21 SP0 on one installation: opened, updated, '
               'saved and measured after restart. See docs/NATIVE-RUN-2.md.'),
    'pending': dict(
        writes='the value and the marks of a pending edit. Solid and display keep their old bytes',
        offline='two gap checks, plus independent byte reconstruction for the default framed route. '
                'Experimental follow verifies the scalar records only on the second path',
        native='CATIA V5R21 SP0 took one such edit at Update, on a part generated here. No part of another '
               'origin was shown to CATIA with such an edit.'),
    'pending, older form': dict(
        writes='the value and the marks, in the form before R18. No number in the header of the parameter changes',
        offline='every changed byte is named and the marks are complete',
        native='Never shown to CATIA.'),
    'transplant': dict(
        writes='the rows of a feature of another part, appended to the specification and marked as pending. '
               'Solid and display stay those of the part before',
        offline='every row reads again, the feature means what it meant in its donor, the rows of the host are '
                'untouched but for marks and for the lists of part and body, and the marks are complete',
        native='Never shown to CATIA. CATIA V5R21 SP0 built a part that had no stored solid, once, and took one '
               'pending value. Whether it builds a feature that arrived this way is not known.'),
    'new': dict(
        writes='a complete part of a generated family with its own identity',
        offline='read again and reversed by catre.editor at every step',
        native='Parts of these families were opened, edited and saved by CATIA V5R21 SP0 on one installation. '
               'See docs/NATIVE-RUN-1.md and docs/NATIVE-RUN-2.md.'),
}

TEMPLATES = {
    'K5.7': 'examples/native/K5_7.CATPart', 'K5.9': 'examples/native/K5_9.CATPart',
    'K5.11': 'examples/native/K5_11.CATPart', 'K5.12': 'examples/native/K5_12.CATPart',
    'K5.13': 'examples/native/K5_13.CATPart', 'K13': 'examples/features/K13_blind.CATPart',
    'K14': 'examples/features/K14_through.CATPart', 'K15': 'examples/features/K15_counterbore.CATPart',
    'K16': 'examples/features/K16_thread.CATPart', 'K18': 'examples/features/K18_two_holes.CATPart',
    'K19': 'examples/features/K19_pocket_hole.CATPart', 'K20': 'examples/features/K20_positioned.CATPart',
}
DESCRIPTIONS = {
    'K5.7': 'plate with a blind rectangular pocket', 'K5.9': 'plate with a blind circular pocket',
    'K5.11': 'plate with a blind circular pocket, constrained sketch',
    'K5.12': 'plate with a blind circular pocket, with default values',
    'K5.13': 'plate with a blind circular pocket, the layout of the first native run',
    'K13': 'plate with a blind hole', 'K14': 'plate with a through hole', 'K15': 'plate with a counterbored hole',
    'K16': 'plate with a threaded hole', 'K18': 'plate with a blind and a through hole',
    'K19': 'plate with a circular pocket and a through hole',
    'K20': 'plate with a circular pocket and a through hole positioned by two distances',
}
TRIALS = (1.0, -1.0, 0.5, -0.5, 2.0, -2.0, 0.25, -0.25)
_DRIVERS = {}   # family -> dimension -> (name, factor), filled by experiment on the first part of a family


class Refused(ValueError):
    pass


def demand(ok, why):
    if not ok:
        raise Refused(why)


@dataclass
class Parameter:
    name: str | None          # the name CATIA lists it under, or None where CATIA does not list it
    serial: int               # the number of its object in the specification
    value: float | None       # None where the parameter holds no number
    unit: str                 # mm or deg
    routes: tuple = ()        # the routes by which it can be changed, strongest first
    key: str | None = None    # its dimension in catre.editor, where that drives it
    factor: float | None = None   # value = factor * dimension
    reason: str | None = None     # why there is no pending route
    name_from: str = 'catia'  # 'catia': composed as CATIA lists it (H-161). 'stored': names kept in the file
    used_by: tuple = ()
    role: str | None = None   # what the parameter is called in the file
    compact: bool = False     # one-byte REAL, no fixed-width payload

    @property
    def id(self):
        """Always there and always unique in a part, unlike the name: # and the number of the object."""
        return f'#{self.serial}'

    @property
    def label(self):
        return self.name or f'{self.role or "parameter"} {self.id}'

    def plain(self):
        return dict(id=self.id, name=self.name, role=self.role, value=self.value, unit=self.unit,
                    routes=list(self.routes), dimension=self.key, dimension_value=self.dimension_value,
                    reason=self.reason, name_from=self.name_from, compact=self.compact)

    @property
    def _full_value(self):
        """Preserve the unique full-width shorthand even when compact defaults are numeric."""
        return self.value is not None and not self.compact

    @property
    def dimension_value(self):
        """Value in the editor key's units. The parameter itself uses CATIA's units."""
        return self.value / self.factor if self.key else None


class Feature:
    """The parameters under one step of the tree, by attribute: part.feature('Pad_Block').length = 20"""
    def __init__(self, part, step):
        object.__setattr__(self, '_part', part)
        object.__setattr__(self, '_step', step)
        found = [p for p in part.parameters if p.name and step in p.name.split('\\')[1:-1]]
        demand(found, f'no feature {step!r} with a length or angle')
        object.__setattr__(self, 'parameters', found)

    def _tail(self, p):
        steps = p.name.split('\\')
        return steps[len(steps)-1-steps[::-1].index(self._step)+1:]

    def _find(self, attribute):
        want = re.sub(r'[^a-z0-9]', '', attribute.lower())
        squeeze = lambda steps: re.sub(r'[^a-z0-9]', '', ''.join(steps).lower())
        exact = [p for p in self.parameters if squeeze(self._tail(p)) == want]
        last = [p for p in self.parameters if squeeze(self._tail(p)[-1:]) == want]
        for found in (exact, last, [p for p in last if p._full_value]):
            if len(found) == 1:
                return found[0]
        choices = sorted('_'.join(self._tail(p)) for p in self.parameters)
        raise Refused(f'{attribute!r} names no single parameter of {self._step}. There are: {", ".join(choices)}')

    def __getattr__(self, attribute):
        return self._find(attribute).value

    def __setattr__(self, attribute, value):
        self._part.set(self._find(attribute).name, value)


class Part:
    def __init__(self, raw, *, _split=None):
        demand(isinstance(raw, (bytes, bytearray)) and 0 < len(raw) <= LIMIT, 'expected the bytes of a CATPart')
        self.raw = bytes(raw)
        self.sha256 = sha256(self.raw).hexdigest()
        self._split = _split
        self._changes = []
        self._parameters = None
        self.form, self.version, self.release = self._identify()
        self.family, self._dimensions = None, {}
        if self.form == 'framed':
            from . import editor
            try:
                found = editor.inspect(self.raw)
                self.family, self._dimensions = found['family'], dict(found['editable_mm'])
            except (ValueError, ImportError):
                pass

    # reading

    def _streams(self):
        from tools import links164
        try:
            return (self._split or links164.streams)(self.raw)
        except Exception as exc:
            raise Refused('not a CATPart that the container reader follows') from exc

    def _identify(self):
        from tools import older162
        spec, _ = self._streams()
        demand(spec is not None and len(spec) > 8, 'no specification stream')
        form = 'older' if spec[:4] in older162.MAGICS else 'framed' if spec[:4] == b'OSMX' else None
        demand(form, 'unknown form of the specification')
        version = None
        if form == 'framed' and 0x81 <= spec[4] <= 0xd0:
            version = spec[4]-0x81
        elif form == 'older':
            try:
                version = older162.Reader(spec).read().version
            except older162.Stop:
                pass
        found = RELEASE.search(spec[:256])
        return form, version, f'V5R{int(found[1])} SP{int(found[2])}' if found else None

    def _listed(self, raw):
        """serial -> the entry of the reader for this form."""
        if self.form == 'older':
            from tools import elder167
            try:
                return {p['serial']: p for p in elder167.parameters(raw, self._split)}
            except elder167.ERRORS as exc:
                raise Refused(f'not read: {getattr(exc, "why", exc)}') from exc
        from tools import editor156
        try:
            return {p['serial']: p for p in editor156.parameters(raw)}
        except editor156.ERRORS as exc:
            raise Refused(f'not read: {exc}') from exc

    def _drivers(self, listed):
        """dimension of catre.editor -> (serial, factor), found by experiment.

        One dimension is regenerated to another value. The one named, set parameter whose value moved
        in proportion is the parameter that CATIA shows for that dimension.
        """
        from . import editor
        known = _DRIVERS.get(self.family)
        if known is not None and known.keys() == self._dimensions.keys():
            # One family can hold different Hole layouts. Reuse only a complete,
            # unambiguous binding for the exact dimension set in this document.
            by_name = {}
            for serial, item in listed.items():
                name = item['name']
                if name:
                    by_name[name] = serial if name not in by_name else None
            out = {key: (by_name[name], factor) for key, (name, factor) in known.items() if by_name.get(name) is not None}
            if set(out) == set(known) and all(listed[s]['editable'] and listed[s]['value'] is not None
                                              and abs(listed[s]['value']-f*self._dimensions[k]) < 1e-9
                                              for k, (s, f) in out.items()):
                return out
        out = {}
        for key, old in self._dimensions.items():
            for step in TRIALS:
                try:
                    made = editor.edit(self.raw, key, old+step)
                except ValueError:
                    continue
                after = self._listed(made)
                if list(after) != list(listed):
                    break
                moved = [s for s in listed if listed[s]['name'] and listed[s]['value'] is not None
                         and after[s]['value'] != listed[s]['value'] and listed[s]['editable']]
                if len(moved) == 1:
                    s = moved[0]
                    factor = (after[s]['value']-listed[s]['value'])/step
                    if factor in (1.0, 0.5, 2.0) and abs(listed[s]['value']-factor*old) < 1e-9:
                        out[key] = s, factor
                break
        _DRIVERS[self.family] = {key: (listed[s]['name'], factor) for key, (s, factor) in out.items()}
        return out

    @property
    def parameters(self):
        if self._parameters is None:
            listed = self._listed(self.raw)
            drivers = {s: (key, factor) for key, (s, factor) in self._drivers(listed).items()} if self.family else {}
            out = []
            for s, p in listed.items():
                key, factor = drivers.get(s, (None, None))
                routes = (('regenerate',) if key else ()) + (('pending',) if p['editable'] else ())
                unit = 'deg' if (p.get('kind') or p.get('magnitude')) == 'ANGLE' else 'mm'
                users = tuple(p['used_by']) if isinstance(p.get('used_by'), (list, tuple)) else ()
                out.append(Parameter(p['name'], s, p['value'], unit, routes, key, factor, p['reason'],
                                     'stored' if self.form == 'older' else 'catia', users, p.get('role'),
                                     compact=p['compact']))
            self._parameters = out
        return self._parameters

    def find(self, name):
        """A parameter by its id, by CATIA's name, by the end of that name if it is unique, or by its dimension.

        A name is not always there and not always unique in a part of another origin. The id is.
        """
        if isinstance(name, int) and not isinstance(name, bool):
            name = f'#{name}'
        demand(isinstance(name, str) and name, 'a name or an id is needed')
        if re.fullmatch(r'#\d+', name):
            found = [p for p in self.parameters if p.id == name]
            demand(found, f'no parameter {name}')
            return found[0]
        named = [p for p in self.parameters if p.name]
        same = [p for p in named if p.name == name]
        demand(len(same) < 2, f'{len(same)} parameters are called {name!r}. Use an id: '+', '.join(p.id for p in same[:8]))
        ends = [p for p in named if p.name.endswith('\\'+name)]
        for found in ([p for p in named if p.name == name], [p for p in self.parameters if p.key == name],
                      ends, [p for p in ends if p._full_value]):
            if len(found) == 1:
                return found[0]
        demand(len(ends) < 2, f'{name!r} is the end of several names: '+'; '.join(f'{p.name} ({p.id})' for p in ends[:6]))
        some = [p.name for p in named if name.lower() in p.name.lower()][:6]
        raise Refused(f'no single parameter {name!r}' + (f'. Close: {"; ".join(some)}' if some else ''))

    def feature(self, step):
        return Feature(self, step)

    # changing

    def set(self, name, value, route='auto', follow=False):
        """Note one change. Nothing is written before save() or to_bytes()."""
        p = self.find(name)
        demand(isinstance(value, (int, float)) and not isinstance(value, bool) and value == value
               and abs(value) != float('inf'), 'a number is needed')
        demand(route in ('auto', 'regenerate', 'pending'), 'route is auto, regenerate or pending')
        demand(p.value is not None, f'{p.label} holds no number')
        by_key = name == p.key
        stored = float(value) * (p.factor if by_key else 1)
        demand(stored != p.value, f'{name} already is {value:g}')
        if route == 'auto':
            demand(p.routes, f'{p.label} cannot be changed: {p.reason or "no route"}')
            route = p.routes[0]
        demand(route in p.routes, f'{p.label} has no route {route}' + (f': {p.reason}' if route == 'pending' and p.reason else ''))
        demand(all(c['serial'] != p.serial for c in self._changes), f'{p.label} is changed twice')
        self._changes.append(dict(serial=p.serial, name=p.name, label=p.label, old=p.value, new=stored, route=route,
                                  requested_by=name, requested_value=float(value),
                                  key=p.key, factor=p.factor, follow=bool(follow), unit=p.unit))
        return self

    def __setitem__(self, name, value):
        self.set(name, value)

    def __getitem__(self, name):
        p = self.find(name)
        return p.dimension_value if name == p.key else p.value

    def _regenerate(self, raw, changes):
        targets = {c['key']: c['new']/c['factor'] for c in changes}
        return _apply_dimensions(raw, targets)[0]

    def _pending(self, raw, changes):
        follow = changes[0]['follow']
        demand(all(c['follow'] == follow for c in changes), 'choose one propagation mode per pending batch')
        if raw != self.raw:
            # A regeneration must not silently retarget a queued pending change.
            listed = self._listed(raw)
            for c in changes:
                p = listed.get(c['serial'])
                demand(p and p['editable'] and p['name'] == c['name'] and p['value'] == c['old'],
                       'pending parameter changed during regeneration')
        checks = {}
        if self.form == 'older':
            from tools import elder167
            demand(not follow, 'follow requires a framed specification')
            demand(len(changes) == 1, 'one pending change at a time in the older form')
            c = changes[0]
            try:
                made = elder167.edit(raw, c['serial'], c['new'], self._split)
                found = elder167.verify(raw, made, c['serial'], c['new'], self._split)
            except elder167.ERRORS as exc:
                raise Refused(f'{c["label"]}: {getattr(exc, "why", exc)}') from exc
            checks = found['checks']
            demand(found['ok'], 'checks failed: '+', '.join(k for k, v in checks.items() if v is False))
            return made, checks
        from tools import complete169, editor156, pending149
        try:
            if len(changes) == 1:
                c = changes[0]
                made = editor156.edit(raw, c['serial'], c['new'], follow)
                found = editor156.verify(raw, made, c['serial'], c['new'], follow)
                checks = dict(found['checks'])
                demand(found['ok'], 'checks failed: '+', '.join(k for k, v in checks.items() if v is False))
            else:
                made = pending149.apply(raw, {c['serial']: c['new'] for c in changes}, follow)
                before, after = pending149.Part(raw), pending149.Part(made)
                checks['same_length'] = len(made) == len(raw)
                checks['every_value_is_the_new_number'] = all(abs(after.value(c['serial'])-c['new']) < 1e-9 for c in changes)
                checks['part_is_pending'] = bool(after.pending)
                for way in ('links', 'identifier'):
                    a = complete169.left(complete169.gaps(before, complete169.WAYS[way]))
                    b = complete169.left(complete169.gaps(after, complete169.WAYS[way]))
                    checks[f'no_reference_is_left_at_a_changed_object_by_{way}'] = b[0] <= a[0] and b[1] <= a[1]
                demand(all(v is not False for v in checks.values()),
                       'checks failed: '+', '.join(k for k, v in checks.items() if v is False))
        except editor156.ERRORS as exc:
            raise Refused(f'pending edit refused: {exc}') from exc
        from tools.crosscheck165 import Source
        targets = {c['serial']: c['new'] for c in changes}
        try:
            source = Source(raw)
        except (ValueError, KeyError, IndexError, TypeError, OverflowError, RecursionError, struct.error) as exc:
            raise Refused(f'second reader unavailable for this source: {exc}') from exc
        try:
            if follow:
                # H-165 cannot attest to H-170's additional marks.
                source.check_scalars(made, targets)
            elif len(changes) == 1:
                source.check(made, changes[0]['serial'], changes[0]['new'])
            else:
                source.check_many(made, targets)
        except (ValueError, KeyError, IndexError, TypeError, OverflowError, RecursionError, struct.error) as exc:
            raise Refused(f'second reader rejected the edit: {exc}') from exc
        checks['scalar_records_checked_by_the_second_reader'] = True
        checks['confirmed_byte_for_byte_by_the_second_reader'] = None if follow else True
        return made, checks

    def to_bytes(self):
        """The changed part and a report. The part itself stays as it was opened."""
        if not self._changes:
            creation = getattr(self, 'created', None)
            transplant = getattr(self, 'added', None)
            demand(creation or transplant, 'nothing was changed')
            # A freshly built document is already the requested output.
            # A transplant is a pending specification with the host's old solid.
            return self.raw, dict(creation or transplant, sha256=self.sha256, bytes=len(self.raw),
                                  state='an edit is pending' if transplant else 'complete and up to date',
                                  catia_tested=False)
        raw, checks = self.raw, {}
        regenerate = [c for c in self._changes if c['route'] == 'regenerate']
        pending = [c for c in self._changes if c['route'] == 'pending']
        if regenerate:
            raw = self._regenerate(raw, regenerate)
        if pending:
            raw, checks = self._pending(raw, pending)
        routes = sorted({('pending, older form' if self.form == 'older' else 'pending') if c['route'] == 'pending'
                         else 'regenerate' for c in self._changes})
        report = dict(
            source_sha256=self.sha256, sha256=sha256(raw).hexdigest(), bytes=len(raw), form=self.form,
            release=self.release, family=self.family,
            changes=[dict(id=f'#{c["serial"]}', name=c['name'], unit=c['unit'], old=c['old'], new=c['new'], route=c['route'],
                          requested_by=c['requested_by'], requested_value=c['requested_value'],
                          follow=c['follow'] if c['route'] == 'pending' else False,
                          dimension=c['key'] if c['route'] == 'regenerate' else None) for c in self._changes],
            state='complete and up to date' if not pending else
                  'an edit is pending: open in CATIA and update to rebuild the geometry',
            checks=checks, evidence={r: EVIDENCE[r] for r in routes}, catia_tested=False)
        return raw, report

    def save(self, path):
        """Write the changed part to a new file. Never over an existing one."""
        from .mounting_io import publish
        path = Path(path)
        demand(not path.exists(), f'{path.name} exists. Choose a new name')
        raw, report = self.to_bytes()
        publish(path, raw)
        return report

    @property
    def features(self):
        """What stands in the main body, in order: (name, kind). Empty where the rows do not all read."""
        if self.form != 'framed':
            return []
        from tools import graft172
        try:
            return graft172.features(self._streams()[0])
        except (graft172.Refused, graft172.Stop):
            return []

    def tree(self):
        """Everything the specification says, as plain data: every object with its kind, name, owner,
        fields, values and links. For reading a part outside CATIA. Framed parts whose rows all read."""
        from tools import graft172
        demand(self.form == 'framed', 'the tree is read from the framed form only')
        try:
            doc = graft172.Doc(self._streams()[0])
        except (graft172.Refused, graft172.Stop) as exc:
            raise Refused(str(exc)) from exc

        def plain(found):
            if isinstance(found, list):
                return [plain(one) for one in found]
            if isinstance(found, tuple):
                return dict(of=plain(found[0]), field=found[1])
            if isinstance(found, (bytes, bytearray)):
                return found.hex()
            return found

        def node(serial):
            o, link = doc.objects[serial], doc.links[serial]
            out = dict(id=f'#{serial}', kind=o['kind'], role=o['role'])
            if doc.alias(serial):
                out['name'] = doc.alias(serial)
            if o.get('magnitude'):
                out.update(magnitude=o['magnitude'], value=o.get('value'))
            fields = {f['name']: plain(f['value']) for f in o['fields'] if f['value'] is not None and f['name'] != 'MMAlias'}
            if fields:
                out['fields'] = fields
            links = {name: plain(found) for name, found in link['links'].items()}
            if links:
                out['links'] = {k: (f'#{v}' if isinstance(v, int) else v) for k, v in links.items()}
            kids = [node(k) for k in doc.kids.get(serial, ())]
            if kids:
                out['owns'] = kids
            return out

        return [node(s) for s in doc.objects if doc.owner[s] is None]

    def describe(self):
        return dict(sha256=self.sha256, bytes=len(self.raw), form=self.form, stream_version=self.version,
                    release=self.release, family=self.family, family_is=DESCRIPTIONS.get(self.family),
                    features=[dict(name=n, kind=k) for n, k in self.features],
                    parameters=[p.plain() for p in self.parameters])


def open(source, *, _split=None):
    """A part from a path or from bytes."""
    if isinstance(source, (bytes, bytearray)):
        return Part(source, _split=_split)
    path = Path(source)
    demand(path.is_file(), f'no file {path}')
    demand(path.stat().st_size <= LIMIT, 'file too large')
    return Part(path.read_bytes(), _split=_split)


def families():
    """The parts that can be created: family -> description and dimensions in mm with their defaults."""
    from . import editor
    out = {}
    for family, relative in TEMPLATES.items():
        path = ROOT/relative
        if path.is_file():
            out[family] = dict(description=DESCRIPTIONS[family], dimensions_mm=editor.inspect(path.read_bytes())['editable_mm'])
    return out


def _apply_dimensions(raw, targets):
    """Try each change on a private copy. A later change may make a refused one feasible."""
    from . import editor
    todo = dict(targets)
    if len(todo) > 1 and hasattr(editor, 'edit_many') and editor.inspect(raw).get('hole_slots'):
        # A legal exchange can collide in both intermediate layouts.
        # Give positioned Holes to the final-state compiler as one request.
        try:
            raw = editor.edit_many(raw, todo)
        except ValueError as exc:
            raise Refused(str(exc)) from exc
        todo.clear()
    while todo:
        progress, last = False, None
        for key in list(todo):
            try:
                raw = editor.edit(raw, key, todo[key])
            except ValueError as exc:
                last = exc
                continue
            del todo[key]
            progress = True
        if not progress:
            raise Refused(f'{", ".join(f"{k} = {v:g}" for k, v in todo.items())}: {last}') from last
    found = editor.inspect(raw)['editable_mm']
    demand(all(abs(found[k]-float(v)) < 1e-9 for k, v in targets.items()), 'a dimension did not arrive')
    return raw, found


def new(family, dimensions=None, **more):
    """A new part of a generated family. Dimensions in mm, by key: pocket_radius=18 or {'pocket.radius': 18}."""
    from . import editor
    demand(family in TEMPLATES and (ROOT/TEMPLATES[family]).is_file(), f'no family {family!r}. See families()')
    raw = (ROOT/TEMPLATES[family]).read_bytes()
    have = editor.inspect(raw)['editable_mm']
    wanted = dict(dimensions or {})
    for name, value in more.items():
        keys = [k for k in have if k.replace('.', '_') == name]
        demand(len(keys) == 1, f'{family} has no dimension {name!r}. It has: {", ".join(have)}')
        wanted[keys[0]] = value
    for key, value in wanted.items():
        demand(key in have, f'{family} has no dimension {key!r}. It has: {", ".join(have)}')
        demand(isinstance(value, (int, float)) and not isinstance(value, bool), f'{key} needs a number')
    todo = {k: float(v) for k, v in wanted.items() if float(v) != have[k]}
    if not todo:
        # A part of its own, not the shipped file: one dimension is moved and moved back.
        key = next(iter(have))
        for step in TRIALS:
            try:
                raw = editor.edit(editor.edit(raw, key, have[key]+step), key, have[key])
                break
            except ValueError:
                continue
        else:
            raise Refused('no new identity')
    raw, found = _apply_dimensions(raw, todo)
    demand(all(abs(found[k]-float(v)) < 1e-9 for k, v in wanted.items()), 'a dimension did not arrive')
    part = Part(raw)
    part.created = dict(family=family, dimensions_mm=found, evidence=EVIDENCE['new'], catia_tested=False)
    return part


def add(host, donor, feature, name=None):
    """A new part: the host with one feature of the donor behind its last feature. Both stay as they are.

    The feature comes with its sketch and everything it owns, and is marked as pending: CATIA has to
    build it. A candidate. See EVIDENCE['transplant'].
    """
    from tools import graft172
    host = host if isinstance(host, Part) else open(host)
    donor = donor if isinstance(donor, Part) else open(donor)
    demand(host.form == 'framed' and donor.form == 'framed', 'features move between parts of the framed form only')
    rename = {feature: name} if name else None
    try:
        made, report = graft172.transplant(host.raw, donor.raw, feature, rename)
        found = graft172.check(host.raw, donor.raw, made, feature, rename)
    except (graft172.Refused, graft172.Stop) as exc:
        raise Refused(str(exc)) from exc
    demand(found['ok'], 'checks failed: '+', '.join(k for k, v in found['checks'].items() if not v))
    part = Part(made)
    part.added = dict(report, source_sha256=host.sha256, donor_sha256=donor.sha256, sha256=part.sha256,
                      checks=found['checks'], evidence=EVIDENCE['transplant'])
    return part


def compose(width, length, height):
    """Start a free design in mm: a pad of any size, to which pockets and holes are added.

    This is catre.generator. Where this checkout does not hold it yet, only new() creates parts.
    Finish with built(design).
    """
    try:
        from . import generator
    except ImportError:
        raise Refused('free composition is not in this checkout. Use new() with a family') from None
    return generator.pad(width, length, height)


def built(design):
    """The part of a design made with compose()."""
    try:
        raw, report = design.build()
    except ValueError as exc:
        raise Refused(str(exc)) from exc
    part = Part(raw)
    part.created = dict(family=part.family, composed=report, evidence=EVIDENCE['new'], catia_tested=False)
    return part


def _number(text):
    try:
        return float(text)
    except ValueError:
        raise Refused(f'{text!r} is no number') from None


def _pairs(items):
    out = []
    for item in items:
        name, sep, value = item.rpartition('=')
        demand(sep and name, f'{item!r}: write NAME=VALUE')
        out.append((name, _number(value)))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python3 -m catre.universal', description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('families', help='the parts that can be created, with their dimensions')
    n = sub.add_parser('new', help='create a part of a family')
    n.add_argument('family')
    n.add_argument('output', type=Path)
    n.add_argument('dimension', nargs='*', help='KEY=MM, for example pocket.radius=18')
    s = sub.add_parser('show', help='what a part is and which parameters it has')
    s.add_argument('part', type=Path)
    t = sub.add_parser('tree', help='everything the specification says, as plain data')
    t.add_argument('part', type=Path)
    a = sub.add_parser('add', help='add a feature of another part and write a new file')
    a.add_argument('part', type=Path, help='the part that receives the feature')
    a.add_argument('donor', type=Path, help='the part that has it')
    a.add_argument('feature', help='its name in the donor, as show lists it')
    a.add_argument('output', type=Path)
    a.add_argument('--as', dest='name', help='another name for it in the new part')
    c = sub.add_parser('set', help='change parameters and write a new file')
    c.add_argument('part', type=Path)
    c.add_argument('output', type=Path)
    c.add_argument('change', nargs='+', help='NAME=VALUE. The name as shown, its unique end, or the id, as in #29=20')
    c.add_argument('--pending', action='store_true', help='mark the edit as pending even where the part can be regenerated')
    c.add_argument('--follow', action='store_true', help='H-170: mark through a reference that has no link of its own')
    args = parser.parse_args(argv)
    try:
        if args.command == 'families':
            out = families()
        elif args.command == 'new':
            demand(not args.output.exists(), f'{args.output.name} exists. Choose a new name')
            part = new(args.family, dict(_pairs(args.dimension)))
            out = part.save(args.output)
        elif args.command == 'show':
            out = open(args.part).describe()
        elif args.command == 'tree':
            out = open(args.part).tree()
        elif args.command == 'add':
            demand(not args.output.exists(), f'{args.output.name} exists. Choose a new name')
            part = add(args.part, args.donor, args.feature, args.name)
            out = part.save(args.output)
        else:
            part = open(args.part)
            for name, value in _pairs(args.change):
                part.set(name, value, 'pending' if args.pending else 'auto', args.follow)
            out = part.save(args.output)
    except (Refused, OSError, struct.error) as exc:
        parser.exit(2, f'refused: {exc}\n')
    print(json.dumps(out, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
