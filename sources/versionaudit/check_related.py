from probe import *
from ingest import author_names, norm
from collections import defaultdict

def main():
    rows=list(lines(V/'input.jsonl'))
    current=snapshots()
    names=defaultdict(set)
    idmap=defaultdict(set)
    keymap=defaultdict(set)
    doi=defaultdict(set)
    idx={}
    for i,r in enumerate(rows,1):
        idx[r['id']]=i
        if not r['journal']:continue
        c=current.get(r['arxiv'],{})
        for title in (r['title'],c.get('title','')):
            if title:
                names[norm(title)].add(i)
                key=title.partition(':')[0]
                if key!=title and 5<=len(norm(key))<=14:
                    keymap[norm(key)].add(i)
        if r['arxiv']:
            idmap[r['arxiv']].add(i)
        if r['doi']:
            doi[r['doi'].casefold()].add(i)
    seen=set()
    matches=[]
    def process(p,source):
        t=p['title']
        d=p.get('doi')or''
        kk=keymap.get(norm(t.partition(':')[0]),set())
        tt=names.get(norm(t),set())
        aa=idmap.get(p.get('arxiv',''),set())
        dd=doi.get(d.casefold(),set())
        for i in kk|tt|aa|dd:
            r=rows[i-1]
            if r['source']==p['source']or(r['venue']==p['venue']and str(r['year'])==str(p['year'])and i in dd):
                continue
            shared=author_names(p['authors'])&author_names(r['authors'])
            if i not in (dd|tt|aa)and len(shared)<2:
                continue
            key=i,p['source']
            if key in seen:continue
            seen.add(key)
            info=dict(index=i,id=r['id'],venue=r['venue'],title=r['title'],year=r['year'],matched_by=','.join(s for h,s in ((tt,'title'),(kk,'prefix'),(aa,'arxiv'),(dd,'doi'))if i in h),shared_authors=len(shared),other_title=p['title'],other_venue=p['venue'],other_year=p['year'],other_id=p.get('id')or byurl.get(p['source'],''),other_source=p['source'],other_doi=d,other_arxiv=p.get('arxiv',''),origin=source)
            matches.append(info)
    for p in P.values():process(p,'candidates')
    with gzip.open(BASE/'inventory.jsonl.gz','rt',encoding='utf8')as f:
        for line in f:
            process(json.loads(line),'inventory')
    with (V/'related.jsonl').open('w',encoding='utf8')as stream:
        for p in sorted(matches,key=lambda r:r['index']):
            stream.write(json.dumps(p,ensure_ascii=False)+'\n')
    print('cross matches',len(matches))
    for p in sorted(matches,key=lambda r:r['index']):
        print(p['index'],p['matched_by'],p['shared_authors'],p['other_venue'],p['other_year'],p['other_title'][:47])

if __name__=='__main__':
    main()
