from audit import *
def report():
    docs=candidates();skip=skipped()
    rec=tab(B/'recover.tsv');upcoming=tab(B/'early.tsv')
    groups=defaultdict(Counter)
    def g(r):return groups[r['venue'],int(r['year'])]
    for r in tab(S/'coverage.csv'):g(r)['screened']=int(r['processed'])
    for r in rows(D/'cvf.jsonl'):g(r)['screened']+=1
    records={p.stem for p in (D/'records').glob('*.json')}
    for p,r in docs.items():
        a=g(r);a['candidate']+=1
        if p in skip:a['skip']+=1;continue
        a['record']+=int(p in records)
        a['pdf']+=bool(r['pdf'])
        a['generic']+=r['tasks']==['视觉学习']
    for r in rec:g(r)['proposed']+=1;g(r)['proposed_pdf']+=bool(r['pdf'])
    for r in upcoming:g(r)['early']+=1
    for r in tab(B/'material_links.tsv'):g(r)['materials']+=1
    for r in tab(B/'tasks.tsv'):g(r)['task_fixes']+=1
    for r in tab(B/'related.tsv'):g(r)['related']+=1
    keys='screened candidate skip pdf record generic proposed proposed_pdf early materials task_fixes related'
    report=[dict(venue=v,year=y,**{k:r[k]for k in keys.split()})for (v,y),r in sorted(groups.items())]
    save('coverage.tsv','venue year '+keys,report)
    print('totals',[(k,sum(r[k] for r in report))for k in keys.split()])
    print('years',[ (k,Counter(r['year'] for r in rec if k is None or r['venue']==k))for k in [None,'IJCAI']])
    print('links',Counter(r['venue']for r in tab(B/'material_links.tsv')))
    print('IJCAI',[(r['year'],r['screened'],r['candidate'],r['skip'],r['pdf'],r['record'])for r in report if r['venue']=='IJCAI'])
    print('pdf patterns',Counter((r['year'],r['pdf']==r['source'].rsplit('/',1)[0]+'/'+r['source'].rsplit('/',1)[1].zfill(4)+'.pdf')for r in docs.values() if r['venue']=='IJCAI'))
    model={r['id']:r for r in rec}
    for r in rows(B/'recover.jsonl.gz'):
        i=pid(r['title'])
        if (i in docs or i in skip or model[i]['source']!=r['source']or r['title']!=model[i]['title']):raise ValueError(i)
        del model[i]
    if model:raise ValueError('unexpected entries')
    early={r['id']:r for r in upcoming}
    raw=[r for r in rows(S/'imports'/'declared.jsonl')if pid(r['title'])in early]
    if len(raw)!=len(early):raise ValueError('metadata')
    with gzip.open(B/'early.jsonl.gz','wt',encoding='utf8')as f:
        for r in raw:
            i=pid(r['title']);ref=early[i]
            if i in docs or i in skip or not ref['version']or r['year']!=2027 or ref['posted_by'][:4]!='2026':raise ValueError(i)
            r.update(source=ref['source'],pdf=ref['pdf'],public_by=ref['posted_by'],reviewed_version=ref['arxiv']+ref['version'],confidence=4,evidence='title and author declaration')
            f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print('records delta',sum(p.stat().st_size for p in B.iterdir()))
if __name__=='__main__':report()
