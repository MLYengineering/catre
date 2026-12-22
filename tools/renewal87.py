"""Which operations receive new identifiers after a native Update? Read only.

Compare two channels per operation across three CAAclean save pairs. The object
identifiers come from the specification. The body tags come from the history
stream and point into CGM. The H-085 marker reader is used unchanged.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from catre.check_document import read_regions
from catre.graph import word
from catre.scope import need, read_graph
from tools import revisions85
from tools.mixed55 import Experiment

BUSINESS = ('3286769f3b22c0c125412fc6b8aacef6ca4151fa18e77ee4425e647ee2a0aa6f',
            '0c71749b7c407867b22a619377a3ce7df0d3acaea32df07aea927198700ebf9e')
# Producer action, then whether the operation chain is expected to be renewed.
ACTIONS = dict(plate=('Pad 25 to 27 mm, saved without Update',False),
               version=('Pad 25 to 31 mm, parameter added, Update',True),
               business=('Geometrical set added, Update',False))
PAIRS = dict(revisions85.PAIRS,business=BUSINESS)


def tags(raw):
    """Body tag of every feature with one unambiguous history scope."""
    found = {}
    for scope in read_graph(read_regions(raw)[23].payload)[0].values():
        found.setdefault(scope.feature,set()).add(scope.body)
    return {i:next(iter(v)) for i,v in found.items() if len(v)==1}


def stamp(e,i):
    row = e.rows[i]
    head = e.s[row.offset+13:row.end]
    _,p = word(head,2,e.w)
    _,p = word(head,p,e.w)
    need(head[p]==0xea and head[p+5]==0x80,'record stamp')
    return head[p+6:p+11]


def renewed(first,second,keys):
    """All or none of the keys must change. Anything in between is unexplained."""
    need(all(k in first and k in second for k in keys),'missing record')
    changed = {first[k]!=second[k] for k in keys}
    need(len(changed)==1,'partly renewed operation')
    return changed.pop()


def compare(first,second,*,history=None):
    """The optional history replaces the second one, for a mixed control in memory."""
    a,b = Experiment(first),Experiment(second)
    need([(s.kind,s.operation,s.result) for s in a.chain]==
         [(s.kind,s.operation,s.result) for s in b.chain],'different chain')
    old,new = revisions85.headers(a),revisions85.headers(b)
    before,after = tags(first),tags(second if history is None else history)
    rows = []
    for s in a.chain:
        keys = (s.operation,s.result)
        rows.append(dict(kind=s.kind,operation=s.operation,
                         identifiers=[[old[k],new[k]] for k in keys],
                         tags=[[before[k],after[k]] for k in keys],
                         identifiers_renewed=renewed(old,new,keys),
                         tags_renewed=renewed(before,after,keys)))
    common = [i for i in old if i in new]
    sketches = [i for i in common if a.rows[i].kind=='PRTSketch' and i in before]
    need(all(before[i]==after.get(i) for i in sketches),'sketch tag changed')
    return dict(operations=rows,sketch_tags_kept=len(sketches),
                changed_identifiers={str(i):[a.rows[i].kind,old[i],new[i]] for i in common if old[i]!=new[i]},
                added_identifiers={str(i):[b.rows[i].kind,new[i]] for i in new if i not in old and new[i]},
                previous_maximum=max(old.values()),
                changed_stamps=sum(stamp(a,i)!=stamp(b,i) for i in common))


def stamp_move(words):
    """The H-085 stamp rule alone. Its own function also inserts the words of one known edit."""
    out = list(words)
    out.remove('ShowNoShowStamp')
    out.insert(out.index('_UpdateRegister')+1,'ShowNoShowStamp')
    return out


def transfer(first,second):
    a,b = Experiment(first),Experiment(second)
    common = [w for w in b.w if w in a.w]
    fields = [revisions85.references(e)[0] for e in (a,b)]
    keys = fields[0].keys()
    need(keys<=fields[1].keys(),'lost field')
    return dict(common_words=len(common),stamp_move_holds=common==stamp_move(a.w),
                unchanged_order_holds=common==list(a.w),fields=len(keys),
                changed_markers=sum(fields[0][k].tag!=fields[1][k].tag for k in keys),
                changed_operands=sum(fields[0][k].operand!=fields[1][k].operand for k in keys))


def audit(folder):
    def load(digest):
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest,'wrong development input')
        return raw
    report = {}
    for name,pair in PAIRS.items():
        first,second = map(load,pair)
        action,expected = ACTIONS[name]
        item = compare(first,second)
        for row in item['operations']:
            need(row['identifiers_renewed']==row['tags_renewed']==expected,'renewal rule')
        report[name] = dict(sha256=list(pair),action=action,renewed=expected,**item)
        if name!='plate':
            report[name]['h085_rules'] = transfer(first,second)
            need(report[name]['h085_rules']['stamp_move_holds'],'stamp rule')
        if name=='version':
            mixed = compare(first,second,history=first)['operations']
            need(all(r['identifiers_renewed'] and not r['tags_renewed'] for r in mixed),'mixed control')
            report[name]['mixed_control_disagrees'] = len(mixed)
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path,help='local development files named by SHA-256')
    print(json.dumps(audit(cli.parse_args().directory),indent=1))
