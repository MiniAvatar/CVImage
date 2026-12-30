import argparse,difflib
from collections import Counter
from shared import *

STOP=set('using the learning and for via with from its through our towards'.split())
def words(t):
    return set(re.findall('[a-z0-9]{3,}',t.casefold()))-STOP

def main(ax_path):
    docs={d['id']:d for d in rows(DATA/'candidates.jsonl')}
    used={d['arxiv'] for d in docs.values() if d.get('arxiv')}
    mapping={k:pid for pid,kind,k in rows(DATA/'art-plan.jsonl') if kind=='fig1'}
    missing={d['arxiv']:d for d in rows(ROOT/'bulk/fig1_matches.jsonl') if d['file_name'] in mapping and not docs[mapping[d['file_name']]].get('arxiv') and d['arxiv'] not in used}
    proofs={}
    for ax,t,n in rows(ax_path):
        if ax not in missing:continue
        rec=missing[ax]
        pid=mapping[rec['file_name']]
        doc=docs[pid]
        names={norm(s) for s in n.split(',') if len(norm(s))>3}
        common=names&{norm(s) for s in doc['authors'].split(',') if len(norm(s))>3}
        val=difflib.SequenceMatcher(None,norm(t),norm(doc['title']),autojunk=False).ratio()
        tokens=sorted(words(doc['title'])&words(t))
        accepted=(len(common)>=2 and (val>=.68 or len(tokens)>=2)) or bool(common and val>.8)
        proofs[ax]=dict(pid=pid,arxiv=ax,title=t,authors=n,matched=len(common),overlap=tokens,similarity=round(val,4),checked=accepted)
    save(DATA/'atlas-versions.json',proofs)
    dump(DATA/'atlas-pending.jsonl',[r for ax,r in missing.items() if not proofs.get(ax,{}).get('checked')])
    print('atlas',len(missing),'lookup',len(proofs),Counter(r['checked'] for r in proofs.values()))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('axwriters',type=Path)
    main(parser.parse_args().axwriters)
