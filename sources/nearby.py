import argparse
import collections
import re
from pathlib import Path

from rapidfuzz.fuzz import ratio
from ingest import BASE, author_names, clean, export, lines, norm

def without_model(title):
    title=title.split(':',1)[1] if ':' in title and 0<len(title.split(':',1)[0])<18 else title
    return norm(title)

def terms(title):
    return {s for s in re.findall(r'[a-z0-9]+',title.lower()) if len(s)>3 and s not in ('with','from','based','learning','using','through','towards','model','models','without','network','training','method','networks','toward','beyond')}

def features(title,names):
    return norm(title),without_model(title),terms(title),author_names(names),norm(names.split(',')[0])

def confidence(a,b):
    shared=a[3] & b[3]
    if not shared or len(shared)<2 and a[4]!=b[4]:
        return 0
    if len(a[0])<24 or len(b[0])<24:
        return 0
    if a[0]==b[0] and len(shared)>=2:
        return 100
    if len(shared)<2 and min(len(a[3]),len(b[3]))>1:
        return 0
    if min(len(a[3]),len(b[3]))>4 and len(shared)<3:
        return 0
    if not a[2] or not b[2]:
        return 0
    common=len(a[2]&b[2])
    if common<3:
        return 0
    authors=len(shared)/min(len(a[3]),len(b[3]))
    title=common/min(len(a[2]),len(b[2]))
    if authors<0.5 or title<0.7:
        return 0
    full=ratio(a[0],b[0])
    secondary=ratio(a[1],b[1])
    same_method=not(a[0]!=a[1] and b[0]!=b[1]) or a[0].split(a[1],1)[0]==b[0].split(b[1],1)[0] if a[1] and b[1] else False
    if not same_method:
        return 86 if secondary>=94 else 0
    if full>=94 and authors>=0.6 and title>=0.8:
        return round(full,2)
    if secondary>=97 and full>=75 and title>=0.85 and authors>=0.75:
        return round(secondary,2)
    if full>=80 and authors>=0.6:
        return round(min(93,full),2)
    return 0

def author_index(papers):
    ix=collections.defaultdict(set)
    feats={}
    for idx,p in enumerate(papers):
        f=features(p['title'],p['authors'])
        feats[idx]=f
        for person in f[3]:
            if len(person)>4:
                ix[person].add(idx)
    return feats,ix

def candidates(names,ix):
    hits=collections.Counter()
    for surname in names:
        hits.update(ix.get(surname,()))
    return [ix for ix,value in hits.items() if value>=2 or len(names)==1]

def journal_pairs(papers):
    feats,ix=author_index(papers)
    for i,p in enumerate(papers):
        for j in candidates(feats[i][3],ix):
            if i>=j:
                continue
            q=papers[j]
            conf=confidence(feats[i],feats[j])
            if conf>=80:
                yield {'confidence':conf,'first':p['title'],'venue':p['venue'],'year':p['year'],'source':p['source'],'other':q['title'],'other_venue':q['venue'],'other_year':q['year'],'other_source':q['source']}

def preprints(root,papers):
    pool=[p for p in papers if not p.get('arxiv') or p.get('version_title')]
    feats,ix=author_index(pool)
    for ax,title,authors in lines(root/'dblp/axwriters.jsonl'):
        if not re.fullmatch(r'2[1-6]\d{2}\.\d{4,5}',ax):
            continue
        names=author_names(authors)
        for i in candidates(names,ix):
            p=pool[i]
            if abs(p['year']-2000-int(ax[:2]))>4 or 2000+int(ax[:2])>p['year']+1:
                continue
            f=features(title,authors)
            score=confidence(feats[i],f)
            if score<80:
                continue
            yield {'confidence':score,'venue':p['venue'],'year':p['year'],'title':p['title'],'source':p['source'],'arxiv':ax,'version_title':title,'author_count':len(feats[i][3]&f[3]),'new':not p['pdf']}

def main(root):
    papers=list(lines(BASE/'candidates.jsonl'))
    pairs=list(journal_pairs(papers))
    near=list(preprints(root,papers))
    export(BASE/'version_pairs.jsonl',sorted(pairs,key=lambda p:-p['confidence']))
    export(BASE/'arxiv_near.jsonl',sorted(near,key=lambda p:-p['confidence']))
    for p in (pairs,near):
        print('checked',len(p),'score bands',collections.Counter(int(i['confidence']//5*5)for i in p))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('snapshot',type=Path)
    main(parser.parse_args().snapshot)
