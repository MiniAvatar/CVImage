from collect import *
from ingest import norm,author_names
from collections import defaultdict,Counter
from difflib import SequenceMatcher

Y={r['case']:r for r in sample()}
byid={r['id']:i for i,r in Y.items()}
A=cache()
CONF=re.compile(r'\b(?:CVPR|ICCV|ECCV|NeurIPS|NIPS|ICLR|ICML|AAAI|IJCAI|ACM\s*MM|ACM Multimedia|WACV|BMVC|IROS|ICRA|ICME|ICASSP|ACCV|ISBI|MICCAI|IPMI|ICDAR|SIGGRAPH|ISMAR|ICIP|ICPR|3DV|ICMR|ACM CHI|SIGIR|SIGKDD|IEEE VR|IEEE VIS|Eurographics|workshop|conference|poster|conference version|proceedings)(?=\b|[0-9])',re.I)
JOURNAL=re.compile(r'T[- ]?PAMI|PAMI|IJCV|T[- ]?MM\b|T[- ]?IFS|T[- ]?IP\b|TVCG|TVGC|International Journal of Computer Vision|Journal of|IEEE Transactions|Transactions on|TOG\b|journal|transaction',re.I)
EXPAND=re.compile(r'(?:extend|extension|extending|previous (?:version|paper|work)|earlier (?:version|work)|journal version|follow[- ]?up)',re.I)
def versions(r):
    cur=A.get(r['aid'],{})
    old=cur if not r['pin']or r['pin']==cur.get('version')else A.get(r['aid']+'v'+str(r['pin']),{})
    return old,cur

def save(filename,items):
    path=M/filename
    if not items:return
    with path.open('w',encoding='utf-8',newline='')as stream:
        writer=csv.DictWriter(stream,list(items[0]),delimiter='\t',lineterminator='\n')
        writer.writeheader()
        writer.writerows(items)
    if len(readcsv(path))!=len(items):raise ValueError(path)

def alternatives():
    oa={}
    bydoi={r['doi'].lower():i for i,r in Y.items()if r['doi']and not r['skip']}
    for f in (BASE/'public').glob('oa-*.json'):
        for x in json.loads(f.read_text(encoding='utf8')).get('results',[]):
            d=(x.get('doi')or'').split('doi.org/')[-1].lower()
            if d in bydoi:oa[bydoi[d]]=dict(x,cache=f.name)
    return oa

def diff(r,p):
    if not p:return {'missing'}
    f=set()
    a,b=norm(r['title']),norm(p['title'])
    if a!=b:
        f.add('title')
        if SequenceMatcher(None,a,b).ratio()<0.9:f.add('large_title_gap')
    if len(r['authors'].split(', '))!=len(p['authors']):f.add('author_count')
    if author_names(r['authors'])!=author_names(', '.join(p['authors'])):f.add('authors')
    if r['year']-int(p['updated'][:4])>=2:f.add('older')
    e=p['comment']+' '+p['ref']
    if CONF.search(e):f.add('conference')
    if JOURNAL.search(e):f.add('journal')
    if EXPAND.search(e):f.add('extension')
    if re.search(r'withdraw|reject|removed|retract',e,re.I):f.add('withdrawn')
    if p['version']<A[r['aid']]['version']:f.add('newer')
    if re.search(r'10\.\d{4,9}/',p['ref'])and r['doi']and r['doi'].lower()not in p['ref'].lower():f.add('doi_mismatch')
    return f

def collect_related():
    prefixes=defaultdict(set)
    titles=defaultdict(set)
    arxid=defaultdict(set)
    dois=defaultdict(set)
    for i,r in Y.items():
        if r['skip']:continue
        old,_=versions(r)
        for t in [r['title'],old.get('title','')]:
            if not t:continue
            titles[norm(t)].add(i)
            k=t.split(':')[0]
            if k!=t and 4<=len(norm(k))<=16:prefixes[norm(k)].add(i)
        if r['aid']:arxid[r['aid']].add(i)
        if r['doi']:dois[r['doi'].lower()].add(i)
    items=[]
    seen=set()
    def test(p):
        t=p['title']
        d=(p.get('doi')or'').casefold()
        a=arxid.get(p.get('arxiv'),set())
        b=dois.get(d,set())
        c=titles.get(norm(t),set())
        e=prefixes.get(norm(t.split(':')[0]),set())
        for i in a|b|c|e:
            r=Y[i]
            key=i,p['source'],p['venue']
            if key in seen or p['source']==r['source']or p.get('id')==r['id']:continue
            if p['venue']==r['venue']and p['year']==r['year']and i in b:continue
            common=author_names(r['authors'])&author_names(p['authors'])
            if i not in a|b|c and len(common)<2:continue
            seen.add(key)
            items.append(dict(case=i,id=r['id'],venue=r['venue'],year=r['year'],title=r['title'],matches=','.join(label for keys,label in ((a,'arxiv'),(b,'doi'),(c,'title'),(e,'prefix')) if i in keys),authors=len(common),other_pid=p.get('id',''),other_venue=p['venue'],other_year=p['year'],other_title=p['title'],other_source=p['source'],other_doi=d,other_arxiv=p.get('arxiv','')))
    for p in P.values():test(p)
    with gzip.open(BASE/'inventory.jsonl.gz','rt',encoding='utf8')as stream:
        for line in stream:test(json.loads(line))
    items.sort(key=lambda q:q['case'])
    save('related.tsv',items)
    print('related',len(items),Counter(x['matches']for x in items))
    return items

if __name__=='__main__':
    if '--related'in sys.argv:collect_related()
    oa=alternatives()
    print('cached OA',len(oa))
    print('OA preferred',[(i,p.get('version'))for i,x in sorted(oa.items())for p in x['locations']if p.get('version')in('acceptedVersion','publishedVersion')and p.get('pdf_url')])
    print('coverage',sum(1 for p in Y.values()if versions(p)[0]))
