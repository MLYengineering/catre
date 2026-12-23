"""List measured differences between K5.11 and native R21 files. Read only."""
import argparse
from collections import Counter
import json
from pathlib import Path

from catre.cgm_check import counted, objects, payload
from catre.check_document import read_regions
from catre.lineage import confirmed
from catre.scope import need, read_graph
from tools.audit83 import inputs
from tools.di54 import graph
from tools.mixed55 import UNSUPPORTED

EXAMPLES = Path(__file__).resolve().parents[1]/'examples/native'
STATUS = (b'CATContainerLinksUpdateInformation', b'CATContainersForLinksNotUpdated',
          b'NbCATContainersForLinksNotUpdated', b'NbCATContainersForLinksUpdatedWithErrors')


def tag_order(regions):
    """Is the body of an operation allocated before the body of its result?"""
    chain = confirmed(regions[16].payload, regions[23].payload)
    body = {}
    for s in read_graph(regions[23].payload)[0].values():
        body.setdefault(s.feature, s.body)
    return [('first' if s.prior is None else 'later', s.kind, body[s.operation]<body[s.result])
            for s in chain if s.operation in body and s.result in body]


def faces(book, tag):
    level = [tag]
    for kind in (91, 101, 96, 97):
        level = [n for t in level for n in counted(t, payload(book, t, kind))[0]]
    return set(level)


def face_lists(regions):
    """Descending distinct face tags, also where no feature chain is confirmed."""
    scopes, cells, _ = read_graph(regions[23].payload)
    book = objects(regions[20].payload)
    result = []
    for s in scopes.values():
        tags = [int.from_bytes(cells[n].details[-5:-1], 'little') for n in s.nodes]
        if not tags or any(book.get(t, (None,))[0]!=95 for t in tags):
            continue
        try:
            same = set(tags)==faces(book, s.body)
        except UNSUPPORTED:
            continue
        if same:
            result.append((s.feature, tags==sorted(tags, reverse=True)))
    return result


def containers(regions):
    last = [r.payload for r in regions.values() if r.name=='CATPropertySets'][-1]
    return dict(link_status=all(k in last for k in STATUS),
                camera=b'CameraStartupContainer' in regions[7].payload,
                preview=any(r.name=='CATPreview' for r in regions.values()))


def audit(folder):
    orders, lists, parts, files, exceptions = Counter(), Counter(), Counter(), 0, []
    for _, name, raw in inputs(folder):
        try:
            regions = read_regions(raw)
        except UNSUPPORTED:
            continue
        files += 1
        parts.update(k for k, v in containers(regions).items() if v)
        try:
            for position, _, before in tag_order(regions):
                orders[position+('_operation_first' if before else '_result_first')] += 1
        except UNSUPPORTED:
            pass
        try:
            found = face_lists(regions)
        except UNSUPPORTED:
            continue
        rows, *_ = graph(regions[16].payload)
        for feature, ok in found:
            lists['descending' if ok else 'other'] += 1
            if not ok:
                exceptions.append([name, feature, rows[feature-1].kind])
    need(files and orders, 'no readable input')
    mine = {}
    for name in ('K5_7', 'K5_9', 'K5_11'):
        regions = read_regions((EXAMPLES/(name+'.CATPart')).read_bytes())
        mine[name] = dict(operation_first=[[k, b] for _, k, b in tag_order(regions)],
                          face_lists=[[f, ok] for f, ok in face_lists(regions)], **containers(regions))
    return dict(source='https://github.com/huanhuan233/CAAclean at 1df402e', files=files,
                allocation=dict(sorted(orders.items())), face_lists=dict(lists),
                face_list_exceptions=exceptions, containers=dict(sorted(parts.items())), generated=mine)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local development files named by SHA-256')
    print(json.dumps(audit(cli.parse_args().directory), indent=1))
