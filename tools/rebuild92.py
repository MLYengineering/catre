"""Reconstruct the known version edit and compare every R21 document region offline."""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack

from catre.archive import Entry, pack as archive
from catre.body_modes import modes
from catre.check_document import be, read_regions
from catre.scope import need
from tools import (display90, history89, metadata92, preview92, renewal87,
                   revisions85, shape88, spec91, transfer86)
from tools.mixed55 import Experiment


def encode_time(ms):
    ticks = ms*10_000
    return pack('>II',ticks & 0xffffffff,ticks >> 32)


def decode_time(field):
    lo,hi = unpack('>II',field)
    ms,rest = divmod((hi << 32)+lo,10_000)
    need(rest==0,'sub-millisecond catalog clock')
    return ms


@dataclass(frozen=True)
class Catalog:
    save: spec91.Save
    times: dict[int,tuple[int,int]]

    @classmethod
    def read(cls, regions):
        times = {}
        for i,r in regions.items():
            need(r.times[8:16]==r.times[16:],'unequal access and creation times')
            finish,start = (decode_time(r.times[j:j+8]) for j in (0,8))
            need(finish>=start and (start==0)==(i==2),'region clock order')
            times[i] = finish,start
        return cls(spec91.Save.from_root(regions[2].name),times)

    def stamps(self):
        return {i:encode_time(end)+encode_time(start)*2 for i,(end,start) in self.times.items()}

    def display(self):
        end,start = self.times[36]
        need(end>=start+1,'display duration')
        return display90.Save(self.save.epoch,self.save.slot+1,encode_time(start+1),encode_time(end))


def assemble(regions, catalog, edits):
    need(edits.keys() <= {i for i,r in regions.items() if r.kind==2},'non-leaf replacement')
    entries = [Entry(r.name,r.parent,edits.get(i,r.payload) if r.kind==2 else None,r.marker)
               for i,r in regions.items()]
    raw = archive(entries,catalog.save.label(regions[2].name),0,region_stamps=catalog.stamps())
    check = read_regions(raw)
    need(all(check[i].payload==edits.get(i,r.payload) for i,r in regions.items()),
         'packing changed a payload')
    return raw


def validate(source, data):
    """Check the assembled file on the lineage, mode, trim and external mesh paths."""
    from catpart.geometry.export import export_mesh_with_faces

    e = Experiment(source)
    result = revisions85.compare(source,data,False,revisions85.predict(e,False))
    regions = read_regions(data)
    updated = Experiment(data)
    need(modes(updated.s)==regions[30].payload,'mode projection')
    need(regions[26].payload==history89.predict(source)[26],'visible roster')
    clock = Catalog.read(regions)
    layout = history89.measured_layout(source,data)
    need(all(epoch==clock.save.epoch for epoch,_ in layout.stamps),'scope clock')
    need(regions[16].payload==spec91.predict(source,clock.save),'specification clock')
    need(regions[36].payload==display90.predict(source,save=clock.display()),'display state')
    walls = transfer86.walls(data,31)
    _,old,indices,_ = export_mesh_with_faces(source)
    _,points,faces,_ = export_mesh_with_faces(data)
    transfer86.check_mesh(transfer86.predict(old),indices,points,faces)
    return dict(records=result['rows'],mm=result['mm'],cylinders=len(walls),
                vertices=len(points),triangles=len(faces),operations=len(updated.chain))


def build(source, *, catalog=None, layout=None):
    """Default inputs are v1 and the declared edit. Always render a new preview."""
    regions = read_regions(source)
    before = Catalog.read(regions)
    need(assemble(regions,before,{})==source,'source no-op')
    if catalog is None:
        # Keep the source second and timing schedule, reserve a fresh tick range.
        catalog = replace(before,save=replace(before.save,slot=before.save.slot+21))
    save = catalog.save
    edit = metadata92.resave(regions,before.save.epoch,save.epoch)
    old = Experiment(source)
    ids = revisions85.predict(old,False)[0]
    edit[12] = metadata92.product(regions,before.save,save,revisions85.headers(old)[2],ids[2])
    edit[16] = spec91.predict(source,save)
    edit[20] = shape88.predict(source,elapsed=save.epoch-before.save.epoch)
    edit.update(history89.predict(source,layout=layout,epoch=save.epoch))
    edit[36] = display90.predict(source,save=catalog.display())
    edit[43] = metadata92.properties(regions[43].payload,old.s,edit[16])
    edit[45] = preview92.render(assemble(regions,catalog,edit))
    generated = assemble(regions,catalog,edit)
    validate(source,generated)
    return generated


def difference(left,right):
    first = next((i for i,(x,y) in enumerate(zip(left,right)) if x!=y),None)
    if first is None and len(left)!=len(right):
        first = min(len(left),len(right))
    return first


def comparison(left,right):
    a,b = read_regions(left),read_regions(right)
    need(a.keys()==b.keys(),'different directory keys')
    spans = {}
    for i,r in a.items():
        dest = b[i]
        spans[str(i)] = [r.offset,len(r.payload),dest.offset,len(dest.payload),
                         difference(r.payload,dest.payload)]
    at,bt = be(left[8:12]),be(right[8:12])
    return dict(bytes=len(left),sha256=sha256(left).hexdigest(),
                first_file_difference=difference(left,right),
                first_header_difference=difference(left[:64],right[:64]),
                first_tail_difference=difference(left[at:],right[bt:]),
                exact_regions=sum(row[-1] is None for row in spans.values()),
                regions=spans)


def thumbnail(first, second):
    from io import BytesIO
    from PIL import Image,ImageChops,ImageStat

    def decode(raw):
        thumb = read_regions(raw)[45].payload
        need(thumb.startswith(bytes(4)+b'\xff\xd8') and thumb.endswith(b'\xff\xd9'),'JPEG')
        image = Image.open(BytesIO(thumb[4:]))
        need(image.size==(130,110) and image.mode=='RGB','preview format')
        return image

    a,b = decode(first),decode(second)
    masks = [im.getchannel('R').point(lambda r: 255 if r>80 else 0) for im in (a,b)]
    common = ImageChops.darker(*masks).histogram()[255]
    union = ImageChops.lighter(*masks).histogram()[255]
    mean = sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3
    return dict(red_threshold=80,intersection=common,union=union,mean_absolute_rgb=round(mean,4))


def resaves(folder):
    result = {}
    for name,pair in renewal87.PAIRS.items():
        a,b = [read_regions(spec91.checked(folder,k)) for k in pair]
        times = []
        for r in (a,b):
            # Some roots omit the leading zero of a hex word. Use the independent
            # FILETIME for this test of whole-second camera and summary clocks.
            ms = decode_time(r[2].times[:8])
            times.append(ms//1000-11644473600)
        predicted = metadata92.resave(a,*times)
        result[name] = [i for i,payload in predicted.items() if payload==b[i].payload]
    return result


def audit(folder):
    one,two = revisions85.PAIRS['version']
    source = spec91.checked(folder,one)
    candidate = build(source)
    target = spec91.checked(folder,two)
    observed = read_regions(target)
    catalog = Catalog.read(observed)
    layout = history89.measured_layout(source,target)
    contextual = build(source,catalog=catalog,layout=layout)
    # This final control ONLY measures document assembly. It supplies the native
    # JPEG verbatim, separate from both builds above and their stream comparisons.
    replay = assemble(read_regions(contextual),catalog,{45:observed[45].payload})
    need(replay==target,'unexplained differences outside the thumbnail')
    return dict(pair=[one,two],target_bytes=len(target),
                columns=['generated_offset','generated_size','native_offset','native_size',
                         'first_payload_difference'],
                source_only=comparison(candidate,target),
                with_save_context=comparison(contextual,target),
                checks=validate(source,candidate),preview=thumbnail(candidate,target),
                extracted=dict(root_coordinates=2,region_timing_pairs=len(catalog.times),
                               scope_order=len(layout.scope_order),cell_order=len(layout.cell_order),
                               scope_clocks=len(layout.stamps)),
                replay_with_native_jpeg=dict(supplied_bytes=len(observed[45].payload),
                                             exact=replay==target,sha256=sha256(replay).hexdigest()),
                matching_resave_regions=resaves(folder))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path,help='directory of SHA-named development inputs')
    cli.add_argument('--candidate',type=Path,help='create a new local file from v1 alone')
    args = cli.parse_args()
    if args.candidate:
        data = build(spec91.checked(args.directory,revisions85.PAIRS['version'][0]))
        with args.candidate.open('xb') as f:
            f.write(data)
        print(sha256(data).hexdigest())
    else:
        print(json.dumps(audit(args.directory),indent=2))
