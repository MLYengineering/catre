"""Measure the scope of the R21 framing assumptions across the v6 line cohort."""
import csv
import struct
from verify_links import ROOT, START, cases, tables, section, uint
from catre.sections import compact_at


def audit():
    for digest,b in cases():
        for lo,hi,words in tables(b):
            if '2DLine' not in words:
                continue
            match, = START.finditer(b,lo,hi)
            start = b.rfind(b'OSMX',lo,match.start())
            pos = b.rfind(b'|\x0c',lo,match.start())
            info = dict(sha=digest,lo=lo,dictionary=hi,osmx=start,types=pos,object_table=match.start(),
                        pointer='',width54='',count='',rows='',max_serial='',matches_max='',
                        matches_count='',visual_end='',state='marker_absent')
            if pos>=lo+4 and start>=lo:
                info['pointer'] = int(start+uint(b,pos-4)==hi)
                try:
                    n,k = compact_at(b,pos+6)
                    z = pos+uint(b,pos+2)
                    if z>=match.start():
                        raise ValueError('type end')
                    count,q = compact_at(b,z)
                    if q!=match.start():
                        raise ValueError('unexpected object start')
                    rows,last = section(b,q,hi,words)
                    top = max(x.serial for x in rows)
                    info.update(width54=int(k+54*n==z),count=count,rows=len(rows),max_serial=top,
                                matches_max=int(count==top),matches_count=int(count==len(rows)),
                                visual_end=int(b[last:last+2]==b'|\x0b' and last+uint(b,last+2)+1==hi),
                                state='parsed')
                except (ValueError,IndexError,struct.error):
                    info['state']='unrecognized'
            yield info


if __name__=='__main__':
    rows=list(audit())
    if len(rows)!=106:
        raise SystemExit('v6 cohort missing')
    with (ROOT/'state/h014.csv').open('w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        out.writeheader()
        out.writerows(rows)
    print('tables',len(rows),'parsed',sum(r['state']=='parsed' for r in rows))
    for k in ('pointer','width54','matches_max','matches_count','visual_end'):
        print(k,sum(r[k]==1 for r in rows),'/',sum(r[k]!='' for r in rows))
