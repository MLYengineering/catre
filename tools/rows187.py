"""H-187: every row of the framed specification of R19 and later, token by token.

tools.rows172 reads the framed form as R21 writes it. R19 and R20 write the
same rows and sections with two differences. The type table in front is
empty (`7C 03` in place of `7C 0C`), and a row that is the first of its type
carries the type record itself. A later row names it by its place. This
module reads both, and the shapes R21 and later that the older reader stopped
at. It reads only.
"""
from collections import Counter
import struct

from tools import older162, rows172
from tools.older162 import LIST, Stop

EMPTY_TABLE = b'\x7c\x03\x07\0\0\0\xfe'

# A kind of row has one type, and a type one kind, in all public parts of R19 to R21 (H-188, H-194): a catalogue and a
# number. R18 writes the type of a row in the same form and no kind, so its kind is read here.
CODES = {
    '09dc6411000000eb35dc480000000001':
        '''8:2DAxis_HDirection 9:2DAxis_VDirection 10:SolveManager 11:SketchSupport 12:2DPoint 13:2DLine 14:2DCircle
        15:2DEllipse 18:2DSplineCurve 19:2DCstPoint 25:Intersected3DGeometrySet 27:Imported3DGeometry 28:2DAxis_Origin
        34:2DDatum 36:R6ProjectedGeometrySet 38:R6SilhouetteGeometrySet 39:R7ProjectedGeometrySet
        40:R7IntersectedGeometrySet 42:OffsetGeometrySet 43:R7Imported3DGeometry 53:Imported3DArc''',
    '8086f01c00006ef135daebc0000b71b7':
        '''3:Real 4:Integer 5:String 33:Check 34:Program 35:Formula 38:RelationExpFct 39:RelationExpPg 40:CheckSeverity
        42:RelationSymetric 43:RelationSet 44:Boolean 56:LENGTH 60:ANGLE 72:MASS 79:VOLUME 89:AREA 173:DesignTable
        174:DTSheet 175:DTTextSheet 177:ParameterSet''',
    '09dc6411000000e935dc497800000001':
        '''2:Site 4:Axis1 5:SweepLimitType 6:SimpleLimit 7:PrismLimitType 8:HoleLimitType 9:Limit 10:ChamferRibbon 11:Chamfer
        12:CircPattern 18:CstEdgeRibbon 22:EdgeFillet 25:HoleCounterSunkType 26:HoleCounterBoredType 28:HoleLimit 29:Hole
        30:Mirror 32:Pad 33:Pocket 34:RectPattern 36:Shaft 37:Groove 39:Shell 40:Split 43:Rib 44:Slot 47:Add 48:Remove
        49:Intersect 50:Assemble 53:Profile 54:CenterCurve 55:UserPattern 57:CloseSurface 60:GenerativeTool 63:Thread
        67:ExtrusionDomain 69:MultiPad''',
    '8301432b000001b13918213200000001':
        '''2:AxisSystem''',
    '808998c700004e46364c066900098f57':
        '''2:BrpBRedge 4:BrpIRedge 5:BrpRsur 6:BrpVertex 7:BrpWire 8:ShortBrpLocation''',
    '09dc64110000011e35dc47a100000001':
        '''4:MechanicalPart 7:GeometricalElement3D 10:Solid 13:MechanicalShapeFeature 16:FeatureAXIS 18:FeatureFSUR
        19:FeatureRSUR 20:FeatureFEDGE 21:FeatureREDGE 22:FeatureFVERTEX 23:FeatureBORDERREDGE 24:FeatureWIREREDGE
        25:FeatureBORDERFVERTEX 26:FeatureWIREFVERTEX 30:ConstraintDYS 54:CstAttr_Mode 55:CstAttr_Side
        56:CstAttr_Orientation 57:CstAttr_Parallelism 59:CstAttr_Dimension 60:CstAttr_DimensionAxis 62:MechanicalTool
        68:DefaultValuesBag 69:MechanicalPartProperties 71:dimension3d 72:iconicDimension3d 74:MFparameter 76:MFiconsPlug
        77:GSMTool 87:MfInput 106:HybridBody 120:FeatureIntersectionEdge''',
    '809be8250000584b36fa40d80008119e':
        '''4:GSMMonoDim 5:GSMBiDim 9:GSMInternal 10:GSMPoint 11:GSMPointCoord 12:GSMPointOnSurface 13:GSMPointOnPlane
        14:GSMPointOnCurve 15:GSMPointCenter 17:GSMLine 18:GSMLinePtPt 19:GSMLinePtDir 22:GSMLineNormal 24:GSMCircle
        25:GSMCircleCtrRad 33:GSMCurve 38:GSMDirection 40:GSMPlane 43:GSMPlane2Lines 46:GSMPlaneTangent 47:GSMPlaneNormal
        48:GSMPlaneOffset 49:GSMPlaneOffsetPt 50:GSMPlaneAngle 59:GSMLoft 64:GSMIntersect 65:GSMProject 66:GSMAssemble
        68:GSMSplit 73:GSMScaling 74:GSMSymmetry 76:GSMTranslate 92:GSMHelix 128:GSMLineCorner 187:GSMAxisExplicit''',
    '09dc64110000010335dc485300000001':
        '''2:PRTSketch''',
}
CODES = {bytes.fromhex(family): {int(n): kind for n, _, kind in (w.partition(':') for w in text.split())} for family, text in CODES.items()}


def kind_of(body):
    """The kind that the record of a type stands for, or None."""
    return CODES.get(body[2:18], {}).get(struct.unpack_from('<I', body, 25)[0]) if len(body) == 46 and body[18:25] == b'\7\0\0\0\5\0\t' else None


def record(r):
    """E5, a length and the bytes of a type."""
    r.need(r.byte() == 0xe5, 'type record')
    size = r.uint()
    r.need(r.p+size <= r.stop, 'end')
    r.p += size
    return r.b[r.p-size:r.p]


class Row(rows172.Row):
    """One row. `types` is the table so far: a row of R19 or R20 may add to it."""
    def __init__(self, data, start, stop, words, types=None, inline=False, early=False):
        super().__init__(data, start, stop, words)
        self.forced = False
        self.types, self.inline, self.early = types if types is not None else [], inline, early

    def header(self, o):
        end = self.frame(6)
        if self.early:
            return self.early_header(o, end)
        o['first'] = self.byte()
        self.need(o['first'] in (0, 1, 8), 'header')
        o['flag_at'] = self.p
        o['flag'] = self.byte()
        o['kind'] = self.word('kind')
        o['role'] = self.word('role')
        self.need(self.byte() == 0xea, 'serial')
        start = self.p
        o['serial'] = self.uint()
        self.tokens.append(rows172.Token('serial', start, self.p, o['serial'], 'own'))
        if self.b[self.p:self.p+2] == b'\xfe\xf6':
            self.p += 18
        else:
            start = self.p              # four bytes behind 80, or a number below 5,120 written short
            number = older162.Reader.compact(self)
            self.tokens.append(rows172.Token('stamp', start, self.p, number, 'head'))
            self.p += 1
        if o['flag'] & 8:
            o['extra'] = self.compact()
        o['ident'] = self.compact('ident', 'own')
        o['second'] = self.compact()
        o['third'] = self.compact()
        o['mark'] = self.byte()
        if o['first'] == 8:
            # A second name for the object, such as the key it is known by outside the part.
            o['key_number'] = self.compact()
            o['key'] = self.word('key')
            o['first'] = 0
        self.type(o)
        self.need(self.p == end, 'header end')

    def early_header(self, o, end):
        """R18 keeps the order of the older form: three numbers, a stamp, the flag, the serial. No kind, but the type
        of the row says which it is. Where that is not known the role stands for it."""
        o['first'] = 0
        o['role'] = o['kind'] = self.word('role')
        o['ident'] = self.compact('ident', 'own')
        o['second'], o['third'] = self.compact(), self.compact()
        if self.b[self.p:self.p+2] == b'\xfe\xf6':
            self.p += 18
        else:
            self.need(self.peek() == 0x80, 'stamp')
            self.compact()
            self.p += 1
        o['flag_at'] = self.p
        o['flag'] = self.byte()
        o['flag2'] = self.byte()
        if o['flag'] & older162.EXTRA:
            o['extra'] = self.compact()
        self.need(self.byte() == 0xea, 'serial')
        o['serial'] = self.uint()
        o['mark'] = self.byte()
        o['names'] = [self.word() for _ in range(self.compact())]
        self.type(o)
        o['kind'] = o['tag'] and 1 <= o['tag'] <= len(self.types) and kind_of(self.types[o['tag']-1][1]) or o['role']
        o['first'] = int(o['serial'] == 1)
        self.need(self.p == end, 'header end')

    def type(self, o):
        self.need(o['mark'] in ((0, 1, 2, 3)), 'type mark')
        v = self.peek()
        if self.inline and v == 0xe5:
            body = record(self)
            self.types.append((self.compact('number', 'type number'), body))
            o['tag'], o['brings_type'] = len(self.types), True
        elif self.inline and v == 0xfd:
            self.p += 1
            o['tag'] = self.compact('tag', 'header')
            self.need(1 <= o['tag'] <= len(self.types), 'type index')
        else:
            o['tag'] = self.compact('tag', 'header')
            self.need(not self.inline or not o['tag'], 'type index')

    def _field(self):
        """A field ends with FE, or with a name: a second name the field is known by."""
        closed, self.closed = self.closed, False
        try:
            f = super().field()
        finally:
            self.closed = closed
        if closed:
            if self.peek() == 0xfe:
                self.p += 1
            else:
                f['label'] = self.word('label')
        return f

    def item(self, kind):
        """A catalogue entry may carry a short text in place of its description: EC, a length, the text."""
        if kind == older162.LINK:
            back = self.p
            number = self.compact()
            if self.peek() == 0xec:
                self.p += 1
                size = self.byte()
                self.need(self.p+size <= self.stop, 'end')
                self.p += size
                return number, None
            self.p = back
            self.tokens.pop()
        return super().item(kind)

    def object(self):
        """The fields of the catalogue manager are mostly not closed one by one. In some parts they are."""
        start, tokens, frames, types = self.p, len(self.tokens), len(self.frames), len(self.types)
        try:
            return super().object()
        except Stop:
            if self.b[start+13:start+14] != b'\1':
                raise
            self.p = start
            del self.tokens[tokens:], self.frames[frames:], self.types[types:]
            self.forced = True
            return super().object()

    def field(self):
        if self.forced:
            self.closed = True
        return self._field()

    def described(self, kind):
        """A value with a description behind it. A count below zero is followed by that many names."""
        value = None
        if self.peek() == 0xfe:
            self.p += 1
        else:
            value = self.item(kind)
        start = self.p
        self.need(self.byte() == 0x88, 'description')
        for _ in range(4):
            self.compact()
        self.names()
        for _ in range(self.compact()):
            self.real()
        self.names()
        return value, self.b[start:self.p]

    def names(self):
        count = self.compact()
        if count >= 0xfffffff0:
            for _ in range(0x100000000-count):
                self.word('description')

    def tail(self, o, end):
        """A closing stamp may be written short: a number and one byte."""
        back = self.p
        if self.p < end and end-self.p <= 3 and 0x81 <= self.peek() <= 0xe4:
            number = self.compact('stamp', 'tail')
            if self.p+1 == end:
                o['closing'], o['closing_number'] = self.byte(), number
                return
            self.tokens.pop()
            self.p = back
        super().tail(o, end)

    def link(self, o):
        """The link row. R19 and R20 say in the head what R21 says in a mark: a type, an object it is
        made after, or both."""
        lead = self.b[self.p+6]
        if o.get('opaque') or lead == 1:
            return super().link(o)
        out = dict(at=self.p, owner=None, links={}, spans={})
        end = self.frame(9)
        self.need(end == self.stop, 'row end')
        head = out['head'] = self.byte()
        self.need(not head & ~0x5e, 'link head bits')
        if head & 2:
            out['tag'] = self.compact('tag', 'link')
            if head & 4:
                out['model'] = self.target()
        elif head & 4:
            mark = self.byte()
            self.need(mark in (0, 1), 'link head')
            if mark:
                out['tag'] = self.compact('tag', 'link')
            else:
                out['model'] = self.target()
        if head & 8:
            out['extra'] = self.compact()
        if head & 0x10:
            out['owner'] = self.compact('serial', 'owner')
        if head & 0x40:
            out['position'] = self.compact()
        self.entries(o, out, end)
        return out

    def entries(self, o, out, end):
        self.need(self.frame(10) == end, 'link frame')
        lists = {f['name']: bool(f['marker'] & LIST) for f in o['fields']}
        types = {f['name']: f['type'] for f in o['fields']}
        while self.peek() != 0xfe:
            name = self.word('name')
            start = self.p
            out['links'][name] = self.targets(lists.get(name), types.get(name))
            out['spans'][name] = (start, self.p)
        self.p += 1
        self.need(self.p == end, 'link row not read to its end')

    def targets(self, is_list, kind):
        if not is_list or self.peek() == 0xfd:
            return self.target()
        count = self.compact()
        if not count:
            return []
        self.compact()
        out = []
        for _ in range(count):
            if self.peek() == 0xfe:
                self.p += 1             # an entry that leads nowhere
                out.append(None)
                continue
            mark = self.byte() if kind == rows172.LABELLED and self.peek() < 0x34 else None
            if self.peek() == 0xfb:
                self.p += 1
            found = self.target()
            # An input or output of a relation: 05 in front of an object, 09 in front of a field of one.
            if mark == 9:
                found = found, self.word('via')
            out.append(found)
            self.compact('ident', 'seen')
        return out


class Spec(rows172.Spec):
    row_class = Row

    def __post_init__(self):
        b = self.data
        need = lambda ok, why: (_ for _ in ()).throw(Stop(why, 0)) if not ok else None
        need(b[:4] == b'OSMX', 'not the framed form')
        r = Row(b, 4, len(b), [])
        self.version = r.compact()
        old = b.find(EMPTY_TABLE, 0, 512)
        new = b.find(b'\x7c\x0c', 0, 512)
        self.inline = old > 0 and not 0 < new < old
        self.types_at = old if self.inline else new
        need(self.types_at > 8, 'type table')
        self.early = self.version < 31
        self.directory = struct.unpack_from('<I', b, self.types_at-4)[0]
        need(b[self.directory:self.directory+2] == b'\x7c\x02', 'directory')
        self.dictionary_end = self.directory+struct.unpack_from('<I', b, self.directory+2)[0]
        self.words = self._words()
        types_end = self.types_at+struct.unpack_from('<I', b, self.types_at+2)[0]
        self.types, self.types_count_at = [], None
        if not self.inline:
            r = Row(b, self.types_at+6, types_end, self.words)
            n = r.compact()
            self.types_count_at = (self.types_at+6, r.p)
            self.types = self._types(r, n, types_end)
        r = Row(b, types_end, len(b), self.words)
        self.count = r.compact()
        self.count_at = (types_end, r.p)
        self.objects_at = r.p
        self.objects_end = r.frame(4)
        self.links_at = self.objects_end
        r.p = self.objects_end
        self.links_end = r.frame(8)
        self.visual_at = self.links_end
        r.p = self.links_end
        self.visual_end = r.frame(11)
        need(b[self.visual_end:self.directory] == b'\xfe', 'end of the sections')
        self.spans = self._spans(self.objects_at, self.objects_end, 5, True)
        self.link_spans = self._spans(self.links_at, self.links_end, 9, False)
        need(len(self.spans) == len(self.link_spans), 'rows and link rows')
        self._before = []        # inline form: how many types were known in front of each row

    def _types(self, r, n, end):
        out = []
        for _ in range(n):
            number, body = r.compact(), record(r)
            if r.peek() == 0xe5:
                body += record(r)       # a type made from a prototype names that too
            else:
                r.need(r.byte() == 0xe6, 'type record end')
            r.need(r.byte() == 0x81, 'type record end')
            out.append((number, body))
        r.need(r.p == end, 'type records')
        return out

    def row(self, index):
        if not self.inline:
            return self._read(index)
        while len(self._before) <= index:       # the rows in front may bring types
            at = len(self._before)
            self._before.append(len(self.types))
            if at == index:
                return self._read(index)
            try:
                self._read(at)
            except (Stop, struct.error, IndexError):
                pass
        known, self.types = self.types, self.types[:self._before[index]]
        try:
            return self._read(index)
        finally:
            self.types = known

    def _read(self, index):
        a, b = self.spans[index]
        r = self.row_class(self.data, a, b, self.words, self.types, self.inline, self.early)
        o = r.object()
        c, d = self.link_spans[index]
        k = self.row_class(self.data, c, d, self.words, self.types, self.inline, self.early)
        link = k.link(o)
        o['frames'], link['frames'] = r.frames, k.frames
        return o, link, r.tokens, k.tokens
