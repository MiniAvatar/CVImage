import argparse
from collections import Counter,defaultdict,deque
from shared import *
from expand import options,host
from partition import CORE,JOURNALS,GCS,balance
from catalogue import table

def partition(name):
    supplements=ROOT/'bulk/supplement/eligible.jsonl'
    wanted={r['pid'] for r in rows(supplements) if r['kind'] in ('r37','fig1')}
    skip={d['id'] for d in rows(DATA/'pilot.jsonl')}|{d['id'] for d in rows(DATA/'art-candidates.jsonl')}|wanted
    skip.update(f.stem for f in (DATA/'records').glob('*.json'))
    skip.update(pid for pid,rule,*rest in table('papers.tsv') if rule in ('omit','hold'))
    skip.update(pid for pid,*_ in table('editions.tsv'))
    skip.update(r['pid'] for r in rows(ROOT/'bulk/alternatives/ready.jsonl'))
    for f in LOG.glob('*-paper.jsonl'):
        for q in rows(f):
            if q['event'] in ('verify','empty'):skip.add(q['id'])
    pending=defaultdict(list)
    disabled={'openreview.net'}
    for d in rows(DATA/'pdf-plan.jsonl'):
        if d['id'] in skip or d.get('art'):continue
        candidates=options(d,disabled)
        if not candidates:continue
        archive=[url for url in candidates if host(url)==GCS]
        author=[url for url in candidates if host(url)=='arxiv.org']
        formal=[url for url in candidates if url not in archive+author]
        if d['year']==2027 and author and not archive:
            key,urls='advance',author
        elif formal:key,urls='official',formal
        elif archive:
            key,urls=('journals' if d['venue'] in JOURNALS else 'archive'),archive
        elif author:key,urls='author',author
        else:continue
        if d['id'] in skip:raise ValueError(d['id'])
        skip.add(d['id'])
        pending[key].append(dict(d,pdf=urls[0],alternates=urls[1:]))
    for key,tasks in pending.items():
        output=DATA/f'{name}-{key}.jsonl'
        if output.exists():raise ValueError('refuse to overwrite queue '+str(output))
        if key in ('journals','archive','official'):
            main=list(balance([d for d in tasks if d['venue'] in CORE]))
            follow=list(balance([d for d in tasks if d['venue'] not in CORE]))
            order=[]
            while main or follow:
                order.extend(main[:5])
                order.extend(follow[:1])
                main=main[5:]
                follow=follow[1:]
        else:order=list(balance(tasks))
        if len(order)!=len(tasks) or len(set(r['id'] for r in order))!=len(order):raise ValueError(key)
        dump(output,order)
        print(output.name,len(order),Counter(d['venue'] for d in order[:220]).most_common(12))
    print('supplement',len(wanted))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name')
    args=parser.parse_args()
    if not re.fullmatch('[a-z0-9_-]+',args.name):raise SystemExit('invalid name')
    partition(args.name)
