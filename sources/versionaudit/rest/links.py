from risks import *
from urllib.parse import urlsplit

def importable(url):
    return bool(re.fullmatch(r'https://arxiv\.org/pdf/\d{4}\.\d{4,5}v\d+|https://link\.springer\.com/content/pdf/10\.1007/s11263-\d{3}-\d{5}-[a-z0-9]\.pdf',url))

def locations():
    locs=[]
    def row(i,url,edition,metadata,src,lic='',filename=''):
        r=Y[i]
        locs.append(dict(id=r['id'],queue=i,venue=r['venue'],year=r['year'],title=r['title'],doi=r['doi'],edition=edition,pdf=url,metadata=metadata,source=r['source'],evidence=src,license=lic,snapshot=filename,available_to_selector=int(importable(url))))
    for i,x in sorted(alternatives().items()):
        for p in x['locations']:
            if p.get('version')in('acceptedVersion','publishedVersion')and p.get('pdf_url'):
                row(i,p['pdf_url'],p['version'],x['id'],p.get('landing_page_url',''),p.get('license',''),x['cache'])
    row(2336,'https://arxiv.org/pdf/2506.09557v2','arxiv_successor','https://arxiv.org/abs/2506.09557v2','https://arxiv.org/abs/2608.10954')
    for i in (1549,2213):
        d=Y[i]['doi']
        url='https://link.springer.com/article/'+d
        row(i,'https://link.springer.com/content/pdf/'+d+'.pdf','indexed_open_article'if i==1549 else'inferred_from_open_article',url,url,'cc-by')
    for i,r,p,f in ready():
        if 'newer'not in f:continue
        q=A[r['aid']]
        key=r['aid']+'v'+str(q['version'])
        url='https://arxiv.org/abs/'+key
        row(i,'https://arxiv.org/pdf/'+key,'arxiv_revision',url,url)
    locs.sort(key=lambda x:(x['queue'],-x['available_to_selector'],x['edition']!='publishedVersion'))
    table('locations.tsv',locs)
    choices={}
    for z in locs:
        if z['available_to_selector']:choices.setdefault(z['queue'],z)
    return choices

def compare():
    keys=[defaultdict(set)for i in range(4)]
    def fields(r):
        v=[r.get('arxiv')or'',(r.get('doi')or'').lower(),norm(r['title']),'']
        if ':'in r['title']:v[3]=norm(r['title'].split(':')[0])
        if len(v[3])<4 or len(v[3])>17:v[3]=''
        return v
    for i,r in Y.items():
        if r['skip']:continue
        p,_=versions(r)
        for t in (r['title'],p.get('title','')):
            if not t:continue
            for g,k in zip(keys,fields(dict(r,title=t))):
                if k:g[k].add(i)
    result=[];links=set()
    def review(x):
        vv=fields(x)
        ids=set()
        for g,k in zip(keys,vv):
            if k in g:ids.update(g[k])
        for i in ids:
            r=Y[i];key=(i,x['source'],x['venue'])
            if key in links or x.get('id')==r['id']or x['source']==r['source']:continue
            tags=[tag for tag,g,k in zip(('arxiv','doi','title','prefix'),keys,vv)if i in g.get(k,set())]
            if x['venue']==r['venue'] and str(x['year'])==str(r['year'])and 'doi'in tags:continue
            same=len(author_names(r['authors'])&author_names(x['authors']))
            if tags==['prefix']and same<2:continue
            if not same and not set(tags)&{'doi','arxiv'}:continue
            links.add(key)
            result.append(dict(case=i,id=r['id'],title=r['title'],venue=r['venue'],year=r['year'],source=r['source'],matches=','.join(tags),common=same,other_id=x.get('id',''),other_title=x['title'],other_venue=x['venue'],other_year=x['year'],other_source=x['source'],other_arxiv=x.get('arxiv',''),other_doi=x.get('doi','')))
    for x in P.values():review(x)
    with gzip.open(BASE/'inventory.jsonl.gz','rt',encoding='utf8')as f:
        for t in f:review(json.loads(t))
    result.sort(key=lambda x:(x['case'],x['other_source']))
    if result:table('related.tsv',result)
    return result
if __name__=='__main__':
    print('loc',len(locations()))
    print('related',len(compare()))
