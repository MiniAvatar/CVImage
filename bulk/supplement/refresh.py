import collections

import banana
import diagram
import join
from join import ROOT, db, rows, save

def refresh():
    base = db()
    print('eligible records',len(base))
    join.atlas(base)
    join.library(base)
    join.teaser(base)
    save('diagram_extra',diagram.catalog(base))
    banana.select(base)
    chosen = {}
    duplicates = []
    sources = (('r37','r37_extra'),('fig1','fig1_extra'),('diagram','diagram_extra'))
    for kind,fn in sources:
        for row in rows(ROOT/(fn+'.jsonl')):
            key = (row['pid'],row['number'])
            if key in chosen:
                duplicates.append(dict(**row,kind=kind,preferred=chosen[key]['kind']))
            else:
                chosen[key] = dict(**row,kind=kind)
    save('collisions',duplicates)
    save('eligible',list(chosen.values()))
    print('distinct records',collections.Counter(r['kind']for r in chosen.values()))
    print('individual PNG papers',len({r['pid'] for r in chosen.values() if r['kind']!='diagram'}))

if __name__=='__main__':
    refresh()
