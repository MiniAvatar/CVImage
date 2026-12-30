import collections
import hashlib
import re
import sys
from urllib.parse import parse_qs,urlencode,urlsplit,unquote
from ingest import BASE, export, lines, norm, read
from fetch_metadata import CACHE, fetch

ORDER=('IJCV','TPAMI','ACM MM','TMM','TIP','TVCG','TOG','TIFS','SIGGRAPH','VR','KDD','WWW')
DOMAINS={'arxiv.org','link.springer.com','hal.science','www.nature.com','academic.oup.com','ieeexplore.ieee.org','dl.acm.org','openreview.net','proceedings.mlr.press','ojs.aaai.org','proceedings.neurips.cc','proceedings.iclr.cc','journals.plos.org','openaccess.thecvf.com','www.jmlr.org','jmlr.org'}

def dois():
    for p in lines(BASE/'candidates.jsonl'):
        key=p['doi'].lower()
        if p['venue'] in ORDER and re.fullmatch(r'10\.\d{4,9}/[a-z0-9._()/-]+',key) and not p['pdf']:
            yield p

def batches(limit):
    examined=set()
    for item in lines(BASE/'requests.jsonl'):
        if item.get('valid') and item['name'].startswith('oa-'):
            query=parse_qs(urlsplit(item['url']).query)
            examined.update(query['filter'][0].split(':',1)[-1].lower().split('|'))
    pool=[p for p in dois() if p['doi'].lower() not in examined]
    total=0
    slices=collections.defaultdict(list)
    for v in ORDER:
        group=sorted((p for p in pool if p['venue']==v),key=lambda p:(-p['confidence'],-p['year'],p['doi']))
        if not group:
            continue
        for start in range(0,len(group),60):
            slices[start].append([p['doi'].lower() for p in group[start:start+60]])
    for start in sorted(slices):
        for values in slices[start]:
            if total>=limit:
                return
            query=urlencode({'filter':'doi:'+'|'.join(values),'per_page':len(values),'select':'id,doi,title,locations'})
            name='oa-'+hashlib.sha256(query.encode()).hexdigest()[:14]+'.json'
            cached=(CACHE/name).exists()
            out=fetch(name,'https://api.openalex.org/works?'+query,5000000,30)
            if not out:
                return
            if not cached:
                total+=1

def links():
    lookup={p['doi'].lower():p for p in lines(BASE/'candidates.jsonl') if p.get('doi')}
    seen=set()
    for path in sorted(CACHE.glob('oa-*.json')):
        for x in read(path).get('results',[]):
            doi=unquote(x.get('doi') or '').lower().split('doi.org/')[-1]
            p=lookup.get(doi)
            if not p or norm(x.get('title') or '')!=norm(p['title']):
                continue
            for loc in x.get('locations',[]):
                url=loc.get('pdf_url') or ''
                host=urlsplit(url).netloc
                if host not in DOMAINS or not url.startswith('https://') or not loc.get('is_oa') or (doi,url) in seen:
                    continue
                seen.add((doi,url))
                yield dict(title=p['title'],venue=p['venue'],source=p['source'],doi=doi,openalex=x['id'],url=url,license=loc.get('license'),version=loc.get('version'))

if __name__=='__main__':
    if len(sys.argv)>1:
        n=min(40,max(0,int(sys.argv[1])))
        batches(n)
    approved=list(links())
    export(BASE/'oa_links.jsonl',approved)
    print('Verified DOI links',len(approved),collections.Counter(urlsplit(i['url']).netloc for i in approved),flush=True)
