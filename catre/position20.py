"""Position a Hole with K12's distance and point-on-axis constraints."""
from .construct import constraint_fields, integer, offset_fields
from .foundation import compact
from .links import CORNER_TYPE, indexed, offset_links, vector

X = bytes.fromhex


def bind(word, oid, rows, fields, links, xy):
    """Keep local constraint IDs stable. A coincidence needs no LENGTH."""
    last = max(rows)
    constraints = (last+2, last+4)
    fields[53] = (word('_FtrList')+X('86e8e01a37fe'), fields[53][1],
                  word('bloc_children')+X('84e8e01737fe'), *fields[53][2:])
    children = (58,59,57) if xy[0] else (59,58,57)
    links[53] = (word('_FtrList')+vector(54,55,59,*constraints), links[53][1],
                 word('bloc_children')+vector(*children), *links[53][2:])
    fields[54] = (fields[54][0], word('Constraints')+integer(oid(constraints[-1]))+X('e8f41737fe'),
                  *fields[54][2:])
    links[54] = (word('Constraints')+indexed([(k,oid(k)) for k in constraints]), *links[54])
    for j,key in enumerate(constraints):
        if xy[j]:
            rows[key-1] = ('LENGTH','Offset',0,None,key,None)
            attrs = offset_fields(word,oid(key-1))
            edges = offset_links(53,58-j,59,key-1,oid(key-1))
        else:
            attrs = constraint_fields(word,X)
            pair = vector(59,58-j)
            edges = [('ftype',CORNER_TYPE),('elts',pair),('blocs',pair),('father',53)]
        rows[key] = ('ConstraintDYS','ConstraintDYS',8,10+j,53,2)
        fields[key] = tuple(word(k)+(X(v) if isinstance(v,str) else v)
                            for k,v in attrs)
        links[key] = tuple(word(k)+(compact(v) if isinstance(v,int) else v)
                           for k,v in edges)
