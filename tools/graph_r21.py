"""Offline R21 experiment. Optional --pair verifies downloaded CATIA STEP exports."""
import argparse,csv,hashlib,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.graph import groups,features
from catre.lab import change

def check(ok):
    if not ok: raise ValueError('fixture check failed')

def digest(b): return hashlib.sha256(b).hexdigest()

def cylinders(step):
    # Narrow parser specifically for CATIA AP203 fixture syntax and vertical axes.
    s=step.decode('latin1')
    check('SI_UNIT(.MILLI.,.METRE.)' in s)
    entities={int(k):v for k,v in re.findall(r'#(\d+)=(.*?)\s*;',s,re.S)}
    def xyz(i):
        return tuple(float(x) for x in entities[i].split(',(')[-1].rstrip(') ').split(','))
    for tag in entities.values():
        if tag.startswith('CYLINDRICAL_SURFACE('):
            placement=entities[int(re.search(r'#(\d+)',tag)[1])]
            ids=[int(k) for k in re.findall(r'#(\d+)',placement)]
            if abs(abs(xyz(ids[1])[2])-1)<1e-8:
                yield (*xyz(ids[0])[:2],2*float(tag.split(',')[-1].rstrip(') ')))

def compare(a,b):
    def index(buf):
        ns=[n for _,nodes in groups(buf) for n in nodes]
        result={}
        for n in ns:
            key=(n.ident,n.kind,n.alias)
            result[key]=None if key in result else (n.offset+14,buf[n.offset+14])
        return {k:v for k,v in result.items() if v}
    aa,bb=index(a),index(b)
    both=sorted(aa.keys()&bb.keys())
    changes=[dict(kind=k[1],name=k[2],id=k[0],offset=aa[k][0],old=aa[k][1],new=bb[k][1])
             for k in both if aa[k][1]!=bb[k][1]]
    return len(both),changes

def test(folder,pair=None):
    original=json.loads((ROOT/'state/r21.json').read_text())
    src={k:(folder/(k+'.CATPart')).read_bytes() for k in 'ABCD'}
    for k,data in src.items(): check(digest(data)==original['files'][k])
    a,b=src['A'],src['B']
    count,toggles=compare(a,b)
    check(change(a,'Pad_Base','length',25,27)==src['C'])
    result=dict(matched_records=count,changed_headers=toggles,graph_reproduces_C=True)
    for k,state in [('A','updated'),('B','stale')]:
        fs=features(src[k])
        holes=[x for x in fs if x['kind']=='Hole']
        check(len(holes)==5 and len({x['name'] for x in holes})==5)
        check(len({x['dimensions']['diameter']['offset'] for x in holes})==5)
        result[k]=dict(features=fs)
        if pair:
            base=pair/f'partdesign_holes_{state}'
            doc=json.loads(base.with_suffix('.export.json').read_text(encoding='utf-8-sig'))
            step=base.with_suffix('.stp').read_bytes()
            check(doc['source']['sha256_before']==doc['source']['sha256_after']==digest(src[k]))
            h=doc['output']['sha256']
            check(h==original['records'][int(k=='B')]['step_sha'])
            check(h in (digest(step),digest(step.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))))
            raw=list(cylinders(step))
            verdict={}
            for x in holes:
                for key in ('diameter','counterbore_diameter'):
                    if key not in x['dimensions']: continue
                    target=(*x['local_xy_candidate'],x['dimensions'][key]['value'])
                    verdict[x['name']+'.'+key]=sum(max(abs(a-b) for a,b in zip(target,v))<.001 for v in raw)
            check(len(verdict)==6 and set(verdict.values())=={1})
            states=doc['update_states_before']
            check(len(states)==7 and set(states)=={x['name'] for x in fs})
            for x in fs:
                check(states[x['name']]==('up_to_date' if k=='A' else 'not_up_to_date'))
                check(src[k][x['record']+14]==(8 if k=='A' else 12))
            result[k].update(step_matches=verdict,export_status=states)
    return src,result

def variants(src,result,out):
    out.mkdir(parents=True,exist_ok=False)
    a=src['A']
    flips=result['changed_headers']
    check(len(flips)==14 and all(x['old']==8 and x['new']==12 for x in flips))
    def flagged(buf):
        data=bytearray(buf)
        for x in flips: data[x['offset']] |= 4
        check(features(bytes(data))==features(buf))
        return bytes(data)
    trials=[
        ('E',flagged(a),'Pad_Base',25,'Statuskontrolle ohne Maßänderung'),
        ('F',flagged(src['C']),'Pad_Base',27,'Wie C, dazu 14 Statuskandidaten'),
        ('G',change(a,'CoolingPort_A','diameter',9,9.25),'CoolingPort_A',9.25,'Durchmesser bei X70 Y20'),
        ('H',change(a,'Hole_Blind','diameter',10,10.25),'Hole_Blind',10.25,'Nur die Sackbohrung bei X-65 Y-25')]
    with (out/'Versuche.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';')
        w.writerow('Fall Feature Ziel_mm Zweck SHA256 Bytes_geaendert Oeffnet Warnung Status_vor Wert_vor Update_Status Wert_nach Geometrie_nach Geometrie_neu_geoeffnet Hinweise'.split())
        for label,buf,name,target,note in trials:
            check(len(buf)==len(a))
            (out/(label+'.CATPart')).write_bytes(buf)
            w.writerow([label,name,target,note,digest(buf),sum(x!=y for x,y in zip(a,buf))]+['']*9)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('folder',type=Path)
    cli.add_argument('--pair',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--report',type=Path)
    args=cli.parse_args()
    src,result=test(args.folder,args.pair)
    print('Identical C via feature chain. Matched headers:',result['matched_records'],'deltas:',len(result['changed_headers']))
    if args.report: args.report.write_text(json.dumps(result,indent=2)+'\n')
    if args.out: variants(src,result,args.out)
