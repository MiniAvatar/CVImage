import argparse
from collections import Counter,defaultdict,deque
from shared import *
from expand import host,options
from itertools import islice

CORE={'AAAI','IJCAI','ACM MM','TPAMI','IJCV','CVPR','ICCV','NeurIPS','ICLR','ICML'}
JOURNALS={'ACM MM','IJCV','TPAMI','TIP','TMM','TVCG','TOG','SIGGRAPH','VR','TIFS','JMLR'}
GCS='storage.googleapis.com'

def balance(queue):
    groups=defaultdict(lambda:defaultdict(deque))
    for d in queue:
        groups[(d['venue'],d['year'])][d['tasks'][0]].append(d)
    keys=list(groups)
    while keys:
        for key in list(keys):
            tasks=groups[key]
            name=next(iter(tasks))
            papers=tasks.pop(name)
            yield papers.popleft()
            if papers:tasks[name]=papers
            if not tasks:keys.remove(key)

if __name__=='__main__':
    all_papers=list(rows(DATA/'pdf-plan.jsonl'))
    seen={r['id'] for r in rows(DATA/'accepted.jsonl')} | {r['id'] for r in rows(DATA/'pilot.jsonl')}
    rec=DATA/'records'
    plan=[d for d in all_papers if d['id'] not in seen and not d.get('art') and options(d,{'arxiv.org'})]
    reservations=[d for d in all_papers if d['venue'] in CORE and options(d,{'arxiv.org'}) and not d.get('art')][:400]
    for name in ('proceedings_a','journals_a'):
        seen.update(d['id'] for d in rows(LOG/(name+'.jsonl')))
    seen.update(d['id'] for d in reservations)
    overdue=[d for d in plan if d['id'] not in seen and not (rec/(d['id']+'.json')).exists()]
    candidates=[dict(d,pdf=options(d,{'arxiv.org'})[0],alternates=[]) for d in overdue if d['venue'] in JOURNALS and host(options(d,{'arxiv.org'})[0])==GCS and d['year']<2027]
    first=[d for d in candidates if d['venue'] in ('TPAMI','IJCV','ACM MM')]
    others=[d for d in candidates if d['venue'] not in ('TPAMI','IJCV','ACM MM')]
    head=list(islice(balance(first),135))
    saved={d['id'] for d in head}
    assert saved.isdisjoint(seen)
    final=head+list(balance([d for d in candidates if d['id'] not in saved]))
    print('reservations',Counter(d['venue'] for d in reservations))
    print('journals',len(final),Counter(d['venue'] for d in final[:420]))
    if not (DATA/'journals.jsonl').exists():dump(DATA/'journals.jsonl',final)
