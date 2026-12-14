"""Generate a four-case diagnostic pack from two public CATIA V5R21 originals.
Python 3.11+, no dependencies. Run with python3 R21_Test.py. No upload or CATIA connection.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import urllib.request

REV='1df402e3dcf057fb11d3d3be1602a12e19f9b88b'
BASE=f'https://raw.githubusercontent.com/huanhuan233/CAAclean/{REV}/3DjiexiCAA/tests/fixtures/'
GUIDE="""CATIA V5 – Versuch Pad_Base
Nur Testkopien verwenden. Originale und Varianten nie gleichzeitig laden.
Pro Fall eine frische Sitzung verwenden. CATIA-Version und Update-Modus dokumentieren.
Nicht an produktive Baugruppen oder ein PLM anbinden. Nichts am Original speichern.

1. A und B sind von CATIA erzeugte Kontrollen. A hat das Grundmaß 25 mm.
   Bei B wurde laut Erzeugungsskript das Maß auf 27 mm geändert und ohne Update gespeichert.
   Das gespeicherte Mesh ist bei beiden 25 mm hoch.
2. C wurde aus A auf 27 mm gepatcht. D wurde aus B auf 26 mm gepatcht.
   D prüft, ob ein bereits anstehendes Update das neue Maß übernimmt.
3. Je Fall Datei öffnen. Warnungen, automatisches Update, Pad_Base > Länge und
   tatsächliche Höhe des Grundkörpers zwischen den parallelen Außenflächen erfassen.
   Dialog zur Maßanzeige ohne Bestätigung verlassen. Keine Werte manuell verändern.
4. Normales Part.Update ausführen. Status, Pad-Länge und gemessene Höhe notieren.
   Wenn kein Update erforderlich ist, genau das vermerken. Keine manuelle Reparatur.
5. Als neue Kopie speichern, schließen, neu öffnen. Länge und Höhe erneut prüfen.
   Bei Fehlern abbrechen und Wortlaut notieren. Keine Quellkopie überschreiben.
6. Nur Ergebnisse.csv zurückgeben. Keine Lizenzinformationen oder internen Daten.
   Erfolg pro Fall erfordert Öffnen ohne Reparatur, korrektes Maß und korrekte Höhe
   nach Update und erneutem Öffnen (Toleranz 0,001 mm). Erst A und B validieren.
   Scheitert B, ist D nicht eindeutig interpretierbar. D allein belegt kein Update aus A.
"""
def sha(data):
    return hashlib.sha256(data).hexdigest()

def download(url):
    with urllib.request.urlopen(url,timeout=45) as response:
        return response.read(2_000_000)

def locate(a,b):
    old=struct.pack('<d',25.)
    new=struct.pack('<d',27.)
    positions=[i for i in range(1,min(len(a),len(b))-7)
               if a[i-1]==b[i-1]==0xe6 and a[i:i+8]==old and b[i:i+8]==new]
    if len(positions)!=1: raise ValueError(f'Kein eindeutiger Vergleich: {positions}')
    return positions[0]

def edit(data,i,x):
    result=data[:i]+struct.pack('<d',x)+data[i+8:]
    if len(result)!=len(data) or sum(p!=q for p,q in zip(data,result))!=1:
        raise ValueError('Unerwartete Änderung')
    return result

def build(out,source=None):
    if out.exists(): raise FileExistsError(f'Bitte neues Ziel mit --out wählen: {out}')
    records=[]
    parts=[]
    for state in ('updated','stale'):
        stem='partdesign_holes_'+state
        url=BASE+'catia_r21/'+stem+'.CATPart'
        ref=BASE+'feature_center/catia_r21_exported/'+stem
        def get(link):
            return (source/link.split('/')[-1]).read_bytes() if source else download(link)
        doc=json.loads(get(ref+'.export.json').decode('utf-8-sig'))
        part=get(url)
        step=get(ref+'.stp')
        if not (sha(part)==doc['source']['sha256_before']==doc['source']['sha256_after']):
            raise ValueError('CATPart-Hash')
        if sha(step)!=doc['output']['sha256']:
            step=step.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        if sha(step)!=doc['output']['sha256']: raise ValueError('STEP-Hash')
        parts.append(part)
        records.append(dict(source=url,export=ref+'.export.json',step_sha=sha(step),
                            pad_status=doc['update_states_before']['Pad_Base']))
    a,b=parts
    i=locate(a,b)
    cases=[('A',a,25),('B',b,27),('C',edit(a,i,27),27),('D',edit(b,i,26),26)]
    out.mkdir(parents=True)
    with (out/'Ergebnisse.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,delimiter=';')
        writer.writerow('Fall Datei SHA256 Soll_mm CATIA_Release Modus Oeffnet Warnung Auto_Update Pad_vor Hoehe_vor Update_Status Pad_nach Hoehe_nach Pad_neu_geoeffnet Hoehe_neu_geoeffnet Hinweise'.split())
        for label,data,target in cases:
            name=label+'.CATPart'
            (out/name).write_bytes(data)
            writer.writerow([label,name,sha(data),target]+['']*13)
    (out/'Anleitung.txt').write_text(GUIDE,encoding='utf-8-sig')
    (out/'Quellen.json').write_text(json.dumps(dict(records=records,offset=i,files={k:sha(d) for k,d,_ in cases}),indent=2))
    print('4 Fälle. Offset',i,'Ordner',out.resolve())

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'R21_Test')
    p.add_argument('--source',type=Path,help='Optional local folder with original CATParts, STEP and export JSON')
    args=p.parse_args()
    build(args.out,args.source)
