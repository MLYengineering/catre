"""H-237: what the specification of R17 and R18 needs beside the reader of R19.

tools.rows187 reads versions 28 and 30 with its `early` switch. An object
there does not name its kind. Its type does: a type is a record of 46 bytes
with the identifier of a catalogue and a number in it, and R19 to R21, which
write kind and type side by side, give one kind for each such pair. This
module holds that table, the types made from a prototype, and the checks.

    python3 -m tools.early237 survey [--producer N | --without N]     needs work/spec
"""
import argparse
from collections import Counter
import json
import struct

from tools.older162 import Stop

# Catalogue -> number:kind, as 416,641 rows of R19 to R21 pair them. No pair has two kinds.
_TABLE = {
    '809be8250000584b36fa40d80008119e':
        '3:GSMZeroDim 4:GSMMonoDim 5:GSMBiDim 9:GSMInternal 10:GSMPoint 11:GSMPointCoord 12:GSMPointOnSurface '
        '13:GSMPointOnPlane 14:GSMPointOnCurve 15:GSMPointCenter 17:GSMLine 18:GSMLinePtPt 19:GSMLinePtDir '
        '20:GSMLineAngle 21:GSMLineTangency 22:GSMLineNormal 24:GSMCircle 25:GSMCircleCtrRad 26:GSMCircleCtrPt '
        '27:GSMCircle3Points 28:GSMCircle2PointsRad 33:GSMCurve 35:GSMCorner 36:GSMBoundary 38:GSMDirection '
        '39:GSMPositionTransfo 40:GSMPlane 41:GSMPlaneEquation 42:GSMPlane3Points 43:GSMPlane2Lines '
        '45:GSMPlane1Curve 46:GSMPlaneTangent 47:GSMPlaneNormal 48:GSMPlaneOffset 49:GSMPlaneOffsetPt '
        '50:GSMPlaneAngle 52:GSMOffset 53:GSMSweep 54:GSMSweepSegment 56:GSMSweepUnspec 57:GSMFill 59:GSMLoft '
        '60:GSMLoftSection 64:GSMIntersect 65:GSMProject 66:GSMAssemble 67:GSMInverse 68:GSMSplit 73:GSMScaling '
        '74:GSMSymmetry 75:GSMRotate 76:GSMTranslate 77:GSMAffinity 78:GSMExtrude 79:GSMRevol 80:GSMExtract '
        '82:GSMPointBetween 84:GSMCurvePt 86:GSMSweepUnspecPosInputs 87:GSMExtremum 92:GSMHelix 93:GSMBlend '
        '94:GSMBlendLimit 123:GSMSphere 128:GSMLineCorner 129:GSMLineCornerPoint 133:GSMCurvePtCstCrv '
        '134:GSMGridSet 135:GSMGridSubset 136:GSMGridFace 147:GSMMultiSel 159:GSMUnfold 161:GSMCylinder '
        '172:GSMTriDim 187:GSMAxisExplicit 192:GSMMultiExtract 193:GSMMultiExtractConstraint',
    '09dc64110000011e35dc47a100000001':
        '4:MechanicalPart 7:GeometricalElement3D 8:Geometrical2DWireFrame 10:Solid 13:MechanicalShapeFeature '
        '16:FeatureAXIS 17:FeatureEXTREMITY 18:FeatureFSUR 19:FeatureRSUR 20:FeatureFEDGE 21:FeatureREDGE '
        '22:FeatureFVERTEX 23:FeatureBORDERREDGE 24:FeatureWIREREDGE 25:FeatureBORDERFVERTEX 26:FeatureWIREFVERTEX '
        '29:ConstraintPRT 30:ConstraintDYS 54:CstAttr_Mode 55:CstAttr_Side 56:CstAttr_Orientation '
        '57:CstAttr_Parallelism 59:CstAttr_Dimension 60:CstAttr_DimensionAxis 62:MechanicalTool 68:DefaultValuesBag '
        '69:MechanicalPartProperties 71:dimension3d 72:iconicDimension3d 74:MFparameter 76:MFiconsPlug 77:GSMTool '
        '85:FeatureSuperBRep 87:MfInput 106:HybridBody 120:FeatureIntersectionEdge',
    '8086f01c00006ef135daebc0000b71b7':
        '3:Real 4:Integer 5:String 33:Check 34:Program 35:Formula 38:RelationExpFct 39:RelationExpPg '
        '40:CheckSeverity 41:RelationExpCtr 42:RelationSymetric 43:RelationSet 44:Boolean 56:LENGTH 60:ANGLE '
        '72:MASS 79:VOLUME 89:AREA 107:INERTIA 132:LINEMASS 149:CATOleSite 173:DesignTable 174:DTSheet '
        '175:DTTextSheet 177:ParameterSet 233:CkeLaw 610:EquivalentDimensions',
    '09dc6411000000eb35dc480000000001':
        '8:2DAxis_HDirection 9:2DAxis_VDirection 10:SolveManager 11:SketchSupport 12:2DPoint 13:2DLine 14:2DCircle '
        '15:2DEllipse 18:2DSplineCurve 19:2DCstPoint 23:Projected3DGeometrySet 25:Intersected3DGeometrySet '
        '27:Imported3DGeometry 28:2DAxis_Origin 31:2DFrozenSpline 34:2DDatum 36:R6ProjectedGeometrySet '
        '37:R6IntersectedGeometrySet 38:R6SilhouetteGeometrySet 39:R7ProjectedGeometrySet '
        '40:R7IntersectedGeometrySet 42:OffsetGeometrySet 43:R7Imported3DGeometry 50:OutputManager 51:2DOutput '
        '53:Imported3DArc 54:2DFixTogether 55:2DOutputProfile',
    '09dc64110000010335dc485300000001':
        '2:PRTSketch',
    '09dc6411000000e935dc497800000001':
        '2:Site 4:Axis1 5:SweepLimitType 6:SimpleLimit 7:PrismLimitType 8:HoleLimitType 9:Limit 10:ChamferRibbon '
        '11:Chamfer 12:CircPattern 13:PullDir 14:Draft 18:CstEdgeRibbon 22:EdgeFillet 25:HoleCounterSunkType '
        '26:HoleCounterBoredType 27:HoleCounterDrilledType 28:HoleLimit 29:Hole 30:Mirror 32:Pad 33:Pocket '
        '34:RectPattern 36:Shaft 37:Groove 39:Shell 40:Split 41:Stiffener 43:Rib 44:Slot 45:Thickness 47:Add '
        '48:Remove 49:Intersect 50:Assemble 53:Profile 54:CenterCurve 55:UserPattern 57:CloseSurface '
        '58:ThickSurface 59:EdgeWirePropagation 60:GenerativeTool 63:Thread 67:ExtrusionDomain 69:MultiPad '
        '70:MultiPocket',
    '808998c700004e46364c066900098f57':
        '2:BrpBRedge 3:BrpLocation 4:BrpIRedge 5:BrpRsur 6:BrpVertex 7:BrpWire 8:ShortBrpLocation',
    '8301432b000001b13918213200000001':
        '2:AxisSystem',
    '79d3139b00001c7c45bf10d300000002':
        '2:TTRSSet',
    '6b52b1c600000cbc41f976f100000005':
        '3:SfdIntSection 6:SfdIntSuperTrace 9:SfdIntTrace 12:SfdMoldedSurface 18:SfdIntSplit 21:SfdIntDisconnect '
        '25:SfdFullCFS 31:SfdPlateFRTC 35:SfdStiffenerFRTC 41:SfdBeamFRTC 45:SfdPlateMainContribution '
        '49:SfdStiffenerMainContribution 55:SfdBeamMainContribution 58:SfdOpeningContributionForP 63:SfdHull '
        '65:SfdIntCanonicalSuperTrace 71:SfdSuperFunctionAssemble 77:SfdProjectData 79:SfdCanonicalMoldedSurface '
        '81:SfdTrace 83:SfdSuperTraceCanonic 85:SfdSuperTraceRelimited 87:SfdFreeSuperBeamCFS '
        '95:SfdSuperFunctionAssembleProxy 139:SfmFunctionalLimitPlate 140:SfmFunctionalLimitProfile '
        '142:SfmPhysicalLimitPlate 143:SfmPhysicalLimitProfile',
    '6b52b1c600000e6841f97d6700000005':
        '3:SfdSuperPlate 7:SfdPlate 11:SfdStiffener 17:SfdBeam 21:SfdOpeningP 28:SfdSuperStiffenersSet '
        '38:SfdSuperStiffener 48:SfdPlatesSet 52:SfdStiffenersSet 58:SfdBeamsSet 62:SfdOpeningsPSet '
        '69:SfdProfilesManager 72:SfdPlatesManager 78:SfdConnexionsSet 81:SfdConnexion 84:SfdConnexionDetail '
        '87:SfdFreeSuperBeam',
    '80a91d9c00002b0f38d246a300076c6a':
        '172:ElecCurve 615:ElecRouteBody 636:EhiBundleSegmentBody 637:EhiBundleSegmentRib',
    '6e267dc5000004d43e5523d500000003':
        '6:PrtCFE 22:FunctionalGSMGeomToConnect 25:GSMToolCFE',
    '09dc64110000003c35dc47d800000001':
        '4:Plane',
    'c725d1630000012438abcb6700000001':
        '2:StrSkeleton',
    'b5fa1725000001de3cc3e19700000002':
        '2:IntSection',
    '8b673fb70000024738edf57200000001':
        '3:StrFunRibSweep',
    'b5fa1725000002b93da6ca2200000003':
        '2:CATStrNewAxisFeature',
    'b5fa17250000013f3dc699bf00000003':
        '2:CATStrCutoutFeature',
}
KINDS = {(bytes.fromhex(catalogue), int(number)): kind for catalogue, row in _TABLE.items()
         for number, kind in (x.split(':') for x in row.split())}


def type_key(record):
    """(catalogue, number) of a type record."""
    if record[:2] != b'\x11\x03' or len(record) < 29 or record[24] != 9:
        raise Stop('type record', 0)
    return record[2:18], struct.unpack_from('<I', record, 25)[0]


def kind_of(record):
    """The kind of a type. One that no later part shows keeps its catalogue and number as its name."""
    key = type_key(record)
    return KINDS.get(key) or f'{key[0].hex()}:{key[1]}'


def made_from(table):
    """The section in front of the objects: empty, or one, a count, and per type its record and the record of
    the type it was made from. {type key: key of the prototype}."""
    from tools import rows187
    if table == rows187.EMPTY_TABLE:
        return {}
    r = rows187.Row(table, 6, len(table), [])
    r.need(r.compact() == 1, 'type table')
    out = {}
    for _ in range(r.compact()):
        own = type_key(rows187.record(r))
        out[own] = type_key(rows187.record(r))
    r.need(r.byte() == 0xfe and r.p == len(table), 'type table')
    return out


# ---------------------------------------------------------------- the same rows in the form of R19

def later(spec):
    """An R17 or R18 specification written in the form of R19, for a reader that knows only that. To be read and
    not to be given to CATIA: places in it are not places in the part. Raises Stop where a row does not read."""
    from tools import rows187
    from tools.graft172 import compact, entry, word_ref
    frame = lambda code, body: bytes((0x7c, code))+struct.pack('<I', len(body)+6)+body
    doc = rows187.Spec(spec)
    if not doc.early:
        raise Stop('R19 or later', 0)
    words = {w: i for i, w in reversed(list(enumerate(doc.words)))}
    known, added, objects, links = len(doc.words), [], b'', b''

    def word(text):
        if text not in words:
            words[text] = known+len(added)
            added.append(text)
        return word_ref(words[text])
    for (a, b), (c, d), i in zip(doc.spans, doc.link_spans, range(len(doc.spans))):
        o, link, _, _ = doc.row(i)
        if o.get('opaque'):
            objects, links = objects+spec[a:b], links+spec[c:d]
            continue
        end = o['frames'][1][1]
        head = bytes((8 if o['names'] else o['first'], o['flag']))+word(o['kind'])+word(o['role'])
        head += b'\xea'+struct.pack('<I', o['serial'])+spec[slice(*o['stamp_span'])]
        head += b''.join(compact(o[k]) for k in ('extra', 'ident', 'second', 'third') if k in o)+bytes((o['mark'],))
        if o['names']:                          # R19 writes the count too, and was seen with one name
            head += compact(len(o['names']))+b''.join(map(word, o['names']))
        objects += frame(5, spec[a+6:a+7]+frame(6, head+spec[o['type_at']:end])+spec[end:b])
        if doc.early > rows187.PACKED:
            links += spec[c:d]
            continue
        if 'model' in link:
            raise Stop('an object made after another', c)
        if link.get('kind_name'):
            head = b'\1'+word(link['kind_name'])
        else:
            bits = [(bit, compact(link[k])) for bit, k in ((2, 'tag'), (8, 'extra'), (16, 'owner'), (64, 'position'))
                    if link.get(k) is not None]
            head = bytes((sum(bit for bit, _ in bits),))+b''.join(x for _, x in bits)
        links += frame(9, head+spec[link['frames'][1][0]:d])
    start = bytearray(spec[:doc.types_at-4])
    start[4] = 0x81+31
    if doc.early == rows187.PACKED:
        start += b'\xe7\x84'
    body = rows187.EMPTY_TABLE+spec[slice(*doc.count_at)]+frame(4, objects+b'\xde')+frame(8, links)
    body += spec[doc.links_end:doc.visual_end]+b'\xfe'
    first = rows187.Row(spec, doc.directory+6, doc.dictionary_end, [])
    first.compact()
    table = frame(2, compact(known+len(added))+spec[first.p:doc.dictionary_end]+b''.join(map(entry, added)))
    return bytes(start)+struct.pack('<I', len(start)+4+len(body))+body+table+spec[doc.dictionary_end:]


# ---------------------------------------------------------------- what holds in R19 to R21 and no reader enforces

MAGNITUDES = ('LENGTH', 'ANGLE', 'MASS', 'VOLUME', 'AREA')


def _many(found):
    return found if isinstance(found, list) else [] if found is None else [found]


def serial_of(x):
    """The object a link leads to, also through a field of it."""
    return serial_of(x[0]) if isinstance(x, tuple) else x if isinstance(x, int) else None


def facts(rows, count=None):
    """(fact, serial, holds) over the [(object, link row)] of one part. Nothing here stops the reader."""
    every = {o['serial'] for o, _ in rows}
    held = {o['serial']: (o, link) for o, link in rows if not o.get('opaque')}
    short = {o['serial']: link['owner'] for o, link in rows if o.get('opaque') and link['owner'] is not None}
    kind = lambda s: held[s][0]['kind'] if s in held else None
    link = lambda s, name: held[s][1]['links'].get(name) if s in held else None
    value = lambda s: held[s][0].get('value') if s in held else None
    names = {s: {f['name'] for f in o['fields']} for s, (o, _) in held.items()}
    parts = [s for s in held if kind(s) == 'MechanicalPart']
    yield 'one MechanicalPart', 0, len(parts) == 1
    part = parts[0] if parts else None
    order = [o['serial'] for o, _ in rows]
    yield 'serials rise', 0, order == sorted(set(order))
    if count is not None:
        yield 'the last serial is within the count', 0, max(order) <= count
    for s, (o, row) in held.items():
        if o['kind'] not in ('MechanicalPart', 'CATCatalogManager', 'DefaultValuesBag'):
            yield 'an owner is a row', s, row['owner'] in every
        yield 'made is not behind changed', s, o['third'] <= o['second']
        if row.get('position') is not None:
            yield 'the other number behind the owner is the owner or the part', s, row['position'] in (row['owner'], part)
        if o.get('magnitude') in MAGNITUDES or o['kind'] in MAGNITUDES:
            yield 'the magnitude of a value is its kind', s, o['kind'] == o.get('magnitude')
        yield 'a link is a field of the row', s, set(row['links']) <= names[s]
        for name, found in row['links'].items():
            for x in _many(found):
                if serial_of(x) in short:
                    yield 'a short row is owned by the row that names it', serial_of(x), short[serial_of(x)] == s
                if isinstance(x, tuple) and isinstance(x[0], int):
                    yield 'a field named in a link exists there', s, x[1] in names[x[0]] if x[0] in held else None
                x = serial_of(x)
                if x is not None:
                    yield 'a target is a row', s, x in every
        for x in _many(row['links'].get('_FtrList')):
            x = serial_of(x)
            if x in held:
                yield 'a row in _FtrList is owned by it or by the part', x, held[x][1]['owner'] in (s, part)
    for s in held:
        if kind(s) == 'MFparameter':
            x = serial_of(link(s, 'MAvalue'))
            yield 'MAvalue leads to a value', s, x in held and 'value_type' in held[x][0]
        for side in ('EndLimit', 'StartLimit'):
            if side in names[s] and kind(s) in ('Pad', 'Pocket', 'Hole'):
                x = serial_of(link(s, side))
                y = serial_of(link(x, 'Length'))
                if x is not None and (kind(s) != 'Hole' or side == 'StartLimit'):
                    yield 'a limit has a LENGTH', s, kind(y) == 'LENGTH' and held[y][0].get('magnitude') == 'LENGTH'
        if kind(s) in ('MechanicalTool', 'HybridBody'):
            last = None
            for x in map(serial_of, _many(link(s, '_FtrList'))):
                if x not in held or 'ResultIN' not in names[x] or 'ResultOUT' not in names[x]:
                    continue
                out = link(x, 'ResultOUT')
                if out is None or serial_of(out) == x:
                    continue
                yield 'a ResultOUT is a Solid', x, kind(serial_of(out)) == 'Solid'
                if last is not None:
                    yield 'ResultIN is the ResultOUT before', x, link(x, 'ResultIN') == (last, 'ResultOUT')
                last = x
    for name in ('MainTool', 'CurrentFeature') if part is not None else ():
        yield name+' is a row', part, serial_of(link(part, name)) in held
    from tools import seen187
    for o, name, number, idents, _ in seen187.inputs([r for r in rows if not r[0].get('opaque')]):
        yield 'the number in front of an input is the highest it names', o['serial'], \
            seen187.verdict(number, idents) in ('highest', 'no identifier to hold')


def _add(into, more):
    for k, (good, all_) in more.items():
        have = into.setdefault(k, [0, 0])
        have[0] += good
        have[1] += all_


def measure(spec):
    """One specification: rows, rows read, why others do not, kinds not known, and the facts."""
    from tools import rows187
    errors = (Stop, struct.error, IndexError, KeyError, ValueError)
    out = dict(rows=0, rows_read=0, stops=Counter(), unnamed_kinds=Counter(), facts={}, version=None)
    try:
        doc = rows187.Spec(spec)
    except errors as stop:
        out['stops']['not cut: '+str(getattr(stop, 'why', type(stop).__name__))] += 1
        return out
    out['version'], out['rows'], rows = doc.version, len(doc.spans), []
    for i in range(len(doc.spans)):
        try:
            o, link, _, _ = doc.row(i)
        except errors as stop:
            out['stops'][str(getattr(stop, 'why', type(stop).__name__))] += 1
            continue
        rows.append((o, link))
        out['unnamed_kinds'][o['kind']] += not o.get('opaque') and ':' in o['kind']
    out['rows_read'] = len(rows)
    for fact, _, holds in facts(rows, doc.count):
        _add(out['facts'], {fact: (bool(holds), 1)})
    return out


def survey(producers=None, without=(), releases=('R17', 'R18'), step=1):
    """Every part of these releases, by the version in front of its specification."""
    from tools import corpus187
    table = {}
    for key, about in sorted(corpus187.parts(releases).items())[::step]:
        if producers and about['producer'] not in producers or about['producer'] in without:
            continue
        found = measure(corpus187.spec(key))
        row = table.setdefault(str(found['version']), dict(parts=0, whole=0, rows=0, rows_read=0, stops=Counter(),
                                                           unnamed_kinds=Counter(), producers=set(), facts={}))
        row['parts'] += 1
        row['whole'] += found['rows'] > 0 and found['rows'] == found['rows_read']
        row['producers'].add(about['producer'])
        for k in ('rows', 'rows_read', 'stops', 'unnamed_kinds'):
            row[k] += found[k]
        _add(row['facts'], found['facts'])
    for row in table.values():
        row['producers'] = len(row['producers'])
        row['stops'], row['unnamed_kinds'] = dict(+row['stops']), dict(+row['unnamed_kinds'])
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('survey',))
    parser.add_argument('--producer', type=int, action='append')
    parser.add_argument('--without', type=int, action='append', default=[])
    parser.add_argument('--releases', default='R17,R18')
    parser.add_argument('--step', type=int, default=1, help='every STEP-th part')
    args = parser.parse_args(argv)
    print(json.dumps(survey(args.producer, args.without, args.releases.split(','), args.step), indent=1))


if __name__ == '__main__':
    main()
