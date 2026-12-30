from audit import *
from difflib import SequenceMatcher
def simplify(s):
    return norm(re.sub(r'\\(?:math\w+|text\w*|operatorname|mathrm|rm|bf|it|hspace)|</?(?:sup|sub|i|b)>|\$[^$]{0,2}\$', '',s))
def identity(r):
    return r['venue'],int(r['year'])
def index(docs):
    byname=defaultdict(set)
    for k,r in docs.items():
        for a in names(r):byname[identity(r),a].add(k)
    return byname
def matches(evt,docs,byname):
    authors=names(evt)
    scores=[]
    t=simplify(evt['title'])
    for i,n in Counter(k for a in authors for k in byname[identity(evt),a]).items():
        if n<2 and len(authors)>1:continue
        ref=docs[i]
        if not t:continue
        comp=simplify(ref['title'])
        ratio=SequenceMatcher(None,t,comp,autojunk=False).ratio()
        if ratio>=.68 or n>=3 and n==len(authors):scores.append((ratio,n,i))
    return sorted(scores,reverse=True)
def media():
    docs=candidates();skip=skipped()
    byname=index(docs)
    my={key(r):k for k,r in docs.items()}
    src={r.get('virtual')or'':k for k,r in docs.items()}
    media=[];reject=[];ct=Counter()
    for e in rows(M/'events.jsonl'):
        k=my.get(key(e))or src.get(e['source'])
        if k and k in skip:continue
        if k and all((not e.get(kind) or docs[k].get('has_'+kind)==e[kind])for kind in ('poster','slides')):continue
        m=matches(e,docs,byname)if not k else [(1,len(names(e)&names(docs[k])),k)]
        if not m or m[0][2]in skip:continue
        score,n,i=m[0]
        r=docs[i]
        if not n:continue
        if r.get('has_slides') and not e['poster']or r.get('has_poster') and not e['slides']:continue
        item=dict(id=i,venue=r['venue'],year=r['year'],title=r['title'],event_title=e['title'],matches=n,ratio=round(score,4),official=e['source'],poster=e['poster'],slides=e['slides'],source=r['source'],present=int((D/'records'/(i+'.json')).exists()),status='review')
        if score>=.92 and (len(m)==1 or m[1][0]<.85):item['status']='match'
        if item['status']=='review'and i not in {'c934f5942c845','c26c202aaebaf','c9992b4e63ee4','cac203f2fb5b1','ccbb77cc40244','c05da7292da93','cda8954873688','c2bc9dfdc96d8','cb182dfc5c042'}:continue
        if all(not e[kind]or r.get('has_'+kind)for kind in ['poster','slides']):continue
        media.append(item)
    print('events',len(media),Counter((r['venue'],r['status'])for r in media))
    save('material.tsv','id venue year title event_title matches ratio official poster slides source present status',media)
    htm={r['source']:r for r in rows(S.parent/'bulk'/'cvf_hints.jsonl')}
    for p in rows(D/'cvf-variants.jsonl'):
        if p['reason']!='CVF pending':continue
        e=htm[p['source']]
        m=matches(e,docs,byname)
        ratio,n,i=m[0]if m else(0,0,'')
        if e['title'].startswith(('FVBench:', 'Evaluating Generative Models via One-Dimensional')):ratio,n,i=0,0,''
        d=docs.get(i,{})
        reject.append(dict(id=pid(e['title']),venue=e['venue'],year=e['year'],title=e['title'],source=e['source'],pdf=e.get('pdf',''),matched=i,matches=n,ratio=round(ratio,4),current=d.get('title',''),current_source=d.get('source','')))
    save('cvf.tsv','id venue year title source pdf matched matches ratio current current_source',reject)
    for n,p in enumerate(reject):print(n,p['venue'],p['year'],p['matches'],p['ratio'],p['title'][:33],p['current'][:31])
    print('size',sum(f.stat().st_size for f in B.iterdir()))
if __name__=='__main__':media()
