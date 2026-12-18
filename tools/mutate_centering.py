"""Flip each bit of both centering links singly. Never export broken parts."""
from collections import Counter
import json
from pathlib import Path
import sys
from catre.check_document import read_regions
from catre.k5 import read_window,parse


def run(p):
    read_window(p)
    results=Counter()
    bad=[]
    for r in parse(p).rows[82:84]:
        for off in range(r.link,r.link_end):
            for bit in range(8):
                data=p[:off]+bytes([p[off]^(1<<bit)])+p[off+1:]
                try:
                    read_window(data)
                except ValueError as exc:
                    results[str(exc)]+=1
                    continue
                except Exception as exc:
                    reason=type(exc).__name__+' '+str(exc)
                else:
                    reason='accepted'
                bad.append((off,bit,reason))
    return dict(rejected=sum(results.values()),reasons=results,unexpected=bad)

if __name__=='__main__':
    data=read_regions(Path(sys.argv[1]).read_bytes())[16].payload
    print(json.dumps(run(data),indent=2))
