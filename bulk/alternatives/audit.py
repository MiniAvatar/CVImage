import json,re,collections,hashlib,gzip,html
from pathlib import Path
from datetime import datetime,timezone
from intake import ROOT,queue,digest,blocked,pagepath,page,storefile,DATA,MEDIA,PAGES
from harvest import assess_article,load_ledger
from ijcv import norm

def facts():
    verified,rejected,missing,skipped=assess_article()
    bad={r['pid']:r['reason']for r in rejected}
    for r in queue:
        pid=r['id']
        a=dict(pid=pid,article=r['article'],doi=r['doi'],issue_year=r['year'],title=r['title'],authors=r['authors'],openalex=r['openalex'])
        a['status']=bad.get(pid,'verified')
        if not pagepath(r).exists():
            if a['status']=='verified':a['status']='pending'
            yield a
            continue
        raw=page(r)
        text=raw.decode()
        metas={k:html.unescape(v)for k,v in re.findall(r'<meta name="citation_(\w+)" content="([^"]+)"',text)}
        docs=[json.loads(v).get('mainEntity')for v in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>',text,re.S)]
        doc=next((d for d in docs if isinstance(d,dict)and d.get('@type')=='ScholarlyArticle'),{})
        a.update(article_file=pagepath(r).relative_to(ROOT).as_posix(),article_sha256=digest(raw),publication_date=metas.get('publication_date'),online=metas.get('online_date'),volume=metas.get('volume'),journal=metas.get('journal_title'),title_metadata=doc.get('headline'),author_metadata=[e.get('name')for e in doc.get('author',[])],doi_metadata=doc.get('sameAs'),oa=doc.get('isAccessibleForFree'),license=doc.get('license'),oa_cancellation='retrospective open access cancellation'in text.lower(),cc_by_statement='creative commons attribution 4.0 international license'in text.lower(),document_images=len(doc.get('image',[])),indexed_images=sum(x['pid']==pid for x in verified),body_numbers=re.findall(r'<b id="Fig(\d+)"',text),skip_numbers=[x['number']for x in skipped if x['pid']==pid])
        yield a
def summary(evidence):
    def load(name):
        f=ROOT/(name+'.jsonl')
        return list(map(json.loads,f.read_text(encoding='utf8').splitlines())) if f.exists()else[]
    ready=load('ready')
    omitted=load('rejected-images')
    active=load('pending')
    articles=[x for x in evidence if x['status']=='verified']
    rows=[]
    for a in evidence:
        pid=a['pid']
        subset=[x for x in ready if x['pid']==pid]
        rows.append({'pid':pid,'doi':a['doi'],'article_status':a['status'],'year':a['issue_year'],'included':len(subset),'pending':sum(x['pid']==pid for x in active),'held':sum(x['pid']==pid for x in omitted),'bytes':sum(x['size']for x in subset)})
    report={'asof':datetime.now(timezone.utc).isoformat(timespec='seconds'),'articles':len(rows),'accepted_articles':len(articles),'covered_articles':len({x['pid']for x in ready}),'articles_by_year':dict(collections.Counter(x['year']for x in rows if x['included'])),'ready':len(ready),'ready_by_year':dict(collections.Counter(x['year']for x in ready)),'bytes':sum(x['size']for x in ready),'formats':dict(collections.Counter(Path(x['file']).suffix for x in ready)),'omitted':len(omitted),'pending':len(active),'unique':len({x['sha256']for x in ready}),'robots':{host:digest((ROOT/(host+'-robots.txt')).read_bytes())for host in (PAGES,MEDIA)}}
    print(json.dumps(report,ensure_ascii=False))
    storefile('paper-evidence.jsonl',evidence)
    storefile('coverage.jsonl',rows)
    storefile('statistics.jsonl',[report])
if __name__=='__main__':
    evidence=list(facts())
    summary(evidence)
    for a in evidence:
        if a['status'] not in ('verified','pending'):print(a['pid'],a['status'])
