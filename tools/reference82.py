"""Reproduce the two historical sketch controls, checking the archived evidence first."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from catre.construct import Block
from catre.display import with_display
from catre.k5 import create_k5
from catre.pocket import Window
from catre.product import Identity
from catre.scope import need
from tools.k56 import generate

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = {'K5_5':'h042.json','K5_6':'h043.json'}


def rebuild(name):
    if name=='K5_6':
        return generate()[0]
    need(name=='K5_5','unknown historical reference')
    plate = Window(Block(140,80,16),Block(60,30,10))
    return with_display(create_k5(plate,Identity(1797572000,38311),local_plane=True,
                                  shared=True,axis_constraints=True,dimensions=True))


def reference(name,folder=ROOT.parent):
    """Only fall back on absence. A supplied archive must contain the same document."""
    raw = rebuild(name)
    source = ROOT/'state'/REFERENCES[name]
    recorded = json.loads(source.read_text(encoding='utf8'))['trials'][name]
    digest = sha256(raw).hexdigest()
    need(digest==recorded['sha256'] and len(raw)==recorded['tests']['bytes'],
         'historical reference drift')
    path = folder/('CATIA-'+name.replace('_','.')+'-Skizzentest.zip')
    try:
        archive = ZipFile(path)
    except FileNotFoundError:
        used = False
    else:
        with archive:
            member = name+'.CATPart'
            need(archive.namelist().count(member)==1 and archive.getinfo(member).file_size==len(raw)
                 and archive.read(member)==raw,'historical archive drift')
        used = True
    return raw,dict(source=source.name,sha256=digest,file_span=[0,len(raw)],archive_checked=used)


if __name__=='__main__':
    print(json.dumps({name:reference(name)[1] for name in REFERENCES},indent=2))
