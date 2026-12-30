import collections
import csv
import datetime
import gzip
from html import unescape
import json
import os
import re
from lxml import html

from metadata import HERE, BASE, available, digest, lines, records
from pins import archived
from ingest import author_names, clean, export, norm
from rapidfuzz.fuzz import ratio

DATES={'ICLR':'2026-12-16','AAAI':'2026-11-30','KDD':'2026-11-14'}
TWO={
    '2606.24068':('2026-06-23T02:17:08Z','2026-12-18T18:52:10Z','ObsGraph: Hierarchical Observation Representation for Embodied Reasoning and Exploration','Taekbeom Lee, Youngseok Jang, Jeonghwa Heo, Jeongjun Choi, H. Jin Kim','Taekbeom Lee, Youngseok Jang, Jeonghwa Heo, Jeongjun Choi, H. Jin Kim, Jonghyun Choi'),
    '2609.39227':('2026-09-30T08:02:42Z','2026-12-17T14:20:21Z','Emergent Multi-View Geometry Through Self-Distillation','David Nordström, Thibaut Loiseau, Vincent Lepetit, Michael Felsberg, Guillaume Bourmaud, Fredrik Kahl','David Nordström, Thibaut Loiseau, Vincent Lepetit, Michael Felsberg, Guillaume Bourmaud, Fredrik Kahl')
}
def monthly(items):
    inputs={r['url']:r for r in lines(BASE/'public_inputs.jsonl')if r['name'].startswith('arxiv-')}
    receipts={r['url']:r for r in lines(BASE/'requests.jsonl') if r['valid']}
    origins=collections.defaultdict(set)
    for key,item in items.items():
        origins[item['origin']].add(key)
    evidence={}
    for url,keys in origins.items():
        item=inputs[url]
        path=BASE/'public'/item['name']
        if digest(path)!=item['sha256']:
            raise ValueError(path)
        entries=re.findall(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>',path.read_text('utf8'),re.S|re.I)
        for first,second in entries:
            m=re.search(r'/abs/(\d{4}\.\d{5})',first)
            if not m or m[1]not in keys:
                continue
            key=m[1]
            doc=html.fromstring('<div>'+second+'</div>')
            title=clean(doc.xpath('.//div[contains(@class,"list-title")]')[0].text_content()).split(':',1)[1].strip()
            text=' '.join(clean(n.text_content()) for n in doc.xpath('.//div[contains(@class,"list-comments") or contains(@class,"list-journal-ref")]'))
            linked=re.search(r'/html/'+re.escape(key)+r'v(\d+)',first)
            evidence[key]=dict(seen_by=receipts[url]['time'],ok_title=norm(title)==norm(items[key]['title']),ok_comment=text.startswith(items[key]['announcement']),html_version=int(linked[1])if linked else None)
    return evidence

def feature(title):
    parts=title.split(':',1)
    return norm(title),norm(parts[-1])if len(parts)>1 and len(parts[0])<=18 else norm(title)

def overlap(rows):
    idx=collections.defaultdict(set)
    exact={}
    feats={}
    for row in rows:
        key=row['arxiv']
        authors=author_names(row['authors'])|author_names(row['archive_authors'])
        for a in authors:
            if len(a)>4:
                idx[a].add(key)
        features=[feature(t)for t in [row['title'],row['archive_title']]if t]
        feats[key]=features,authors
        for f in features:
            exact[f[0]]=key
    pairs=[]
    seen=set()
    for p in lines(BASE.parent/'cache/recon/candidates.jsonl'):
        q=feature(p['title'])
        names=author_names(p['authors'])
        candidates=collections.Counter(k for n in names for k in idx.get(n,()))
        if q[0] in exact:
            candidates[exact[q[0]]]+=10
        for k,n in candidates.items():
            if n<2 or p.get('arxiv')==k or (k,p['id'])in seen:
                continue
            seen.add((k,p['id']))
            match=max(max(ratio(q[0],t[0]),ratio(q[1],t[1]))for t in feats[k][0])
            shared=len(names&feats[k][1])
            fraction=shared/max(1,min(len(names),len(feats[k][1])))
            if match>=77 or match>=62 and shared>=3 and fraction>=0.6:
                pairs.append(dict(arxiv=k,id=p['id'],title=p['title'],venue=p['venue'],year=p['year'],source=p['source'],shared=shared,ratio=round(match,1)))
    export(HERE/'pairs.jsonl',pairs)
    print('Near title/author matches',len(pairs))

def compile_records():
    papers={p['arxiv']:p for p in lines(BASE/'candidates.jsonl')if p['year']==2027}
    snapshots=archived()
    if len(snapshots)!=568 or {p['arxiv']for p in snapshots}!=set(papers):
        raise ValueError('Unexpected candidate set')
    if not (HERE/'archive-input.jsonl').exists():
        export(HERE/'archive-input.jsonl',snapshots)
    previous={p['arxiv']:p for p in snapshots}
    current={p['arxiv']:p for p in available()}
    with gzip.open(HERE/'pinned.xml.gz','rb')as f:
        older={p['arxiv']:p for p in records(f.read())}
    check=monthly(papers)
    for key,(v1,v2,t,a,b)in TWO.items():
        item=papers[key]
        current[key]=dict(arxiv=key,published=v1,updated=v2,version=2,title=item['title'],authors=b.split(', '),abstract='',categories=item['categories'],ref='',comment=item['announcement'][10:])
        older[key]=dict(arxiv=key,published=v1,updated=v1,version=1,title=t,authors=a.split(', '),abstract='',categories=item['categories'],ref='',comment='')
    output=[]
    for key,p in sorted(papers.items()):
        seed=previous[key]
        live=current[key]
        snap=older.get(key)
        rec=check[key]
        if not (rec['ok_title'] and rec['ok_comment']) or norm(live['title'])!=norm(p['title']):
            raise ValueError('Metadata mismatch '+key)
        oldurl=seed['pdf']
        pin=re.search(r'/(\d{4}\.\d{5})v(\d+)\.pdf$',oldurl)
        if bool(pin)!=bool(snap) or pin and (pin[1]!=key or int(pin[2])!=snap['version']):
            raise ValueError('Version mismatch '+key)
        if snap and live['published']!=snap['published']:
            print('Date mismatch',key,live['published'],snap['published'])
        a=', '.join(live['authors'])
        b=', '.join(snap['authors'])if snap else ''
        t=snap['title']if snap else ''
        title_delta='changed' if snap and norm(t)!=norm(live['title']) else 'formatting' if snap and clean(t)!=clean(live['title']) else 'same' if snap else ''
        item=dict(id=seed['id'],arxiv=key,venue=p['venue'],year=p['year'],title=p['title'],published=live['published'],updated=live['updated'],available_by=rec['seen_by'],notification_date=DATES[p['venue']],authors=a,author_correction=norm(a)!=norm(p['authors']),categories=live['categories'],abstract=live['abstract'],comment=live['comment'],ref=live['ref'],evidence=p['announcement'],origin=p['origin'],html_version=rec['html_version'],version=live['version'],source='https://arxiv.org/abs/'+key+'v'+str(live['version']),pdf='https://arxiv.org/pdf/'+key+'v'+str(live['version']),queue_pdf=oldurl,archive_version=snap['version']if snap else '',archive_title=t,title_change=title_delta,archive_authors=b,author_change=bool(snap and norm(a)!=norm(b)),archive_comment=snap['comment']if snap else '',archive_updated=snap['updated']if snap else '',archive_source=('https://arxiv.org/abs/'+key+'v'+str(snap['version']))if snap else '')
        output.append(item)
    export(HERE/'checks.jsonl',output)
    print('Monthly snapshots',len(check),'official',len(current),'old versions',len(older),'mismatch',sum(x['version']!=x['html_version']for x in output if x['html_version']),'authors',sum(x['author_correction']for x in output))
    overlap(output)

if __name__=='__main__':
    compile_records()
