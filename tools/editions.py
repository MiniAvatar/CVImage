import argparse,csv,shutil,time
from collections import Counter
from shared import *
from catalogue import table
from extract import extract,fitz,records
from fetch import allow,fetch,blocked
from revision import validate,updates,install
from review import sheet
from fetch import edition_sources

def permitted(url):
    if re.fullmatch(r'https://link\.springer\.com/content/pdf/10\.1007/s11263-\d{3}-\d{5}-[a-z0-9]\.pdf',url):edition_sources.add(url)
    return allow(url)

def select(a):
    file=(ROOT/'sources/versionaudit'/a.input/'changes.tsv').resolve()
    if not file.is_relative_to(ROOT/'sources/versionaudit'):raise ValueError(file)
    candidates={d['id']:d for d in rows(DATA/'candidates.jsonl')}
    rules={v[0]:v for v in table('editions.tsv')}
    for r in csv.DictReader(file.open(encoding='utf-8-sig'),delimiter='\t'):
        pid=r['id']
        d=candidates[pid]
        if norm(r['title'])!=norm(d['title']) or d['venue']!=r['venue'] or d['year']!=int(r['year']):raise ValueError(pid)
        target=r['new_pdf'] if r['decision']=='replace' else '-'
        if target!='-' and (not target or not permitted(target)):raise ValueError(target)
        rule=[pid,target,r['verification'] or r['source'],r['decision'],r['flags'] or r['edition']]
        if pid in rules and rule!=rules[pid]:raise ValueError('edition already specified '+pid)
        rules[pid]=rule
    atomic(DATA/'editions.tsv',''.join('\t'.join(x)+'\n' for x in rules.values()).encode())
    print('rules',len(rules),Counter(row[3] for row in rules.values()))

def run(a):
    if a.select:select(a)
    stage=CACHE/'upgrade'/'editions'
    a.storage=stage
    a.name='editions'
    docs={q['id']:q for q in rows(DATA/'candidates.jsonl')}
    pairs=[]
    for pid,url,origin,kind,reason in table('editions.tsv'):
        if url=='-' or a.ids and pid not in a.ids:continue
        if not permitted(url) or not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
        dest=records/(pid+'.json')
        if dest.exists() and read(dest).get('pdf')==url:continue
        source_kind='arxiv' if url.startswith('https://arxiv.org/') else 'proceedings' if docs[pid]['venue']=='NeurIPS' else 'journal'
        d=dict(docs[pid],pdf=url,alternates=[],version=source_kind,edition_source=origin)
        replacement=re.fullmatch(r'https://arxiv.org/pdf/(\d{4}\.\d{4,5})v\d+',url)
        if replacement and replacement[1]!=d.get('arxiv'):
            d.update(arxiv=replacement[1],previous_arxiv=d.get('arxiv'))
            d.pop('arxiv_license',None)
        staged=stage/(pid+'.json')
        if a.apply:
            if not a.ids:raise ValueError('specific checked IDs are required')
            if staged.is_file():print(install(stage,d,a.replace_crops))
            continue
        if not staged.exists() and a.fetch:
            if shutil.disk_usage(ROOT).free<a.reserve*2**30:break
            state=fetch(d,a)
            if state not in ('ok','skip'):
                print(pid,state,flush=True)
                continue
        pdf=stage/'pdf'/(pid+'.pdf')
        if not staged.exists() and pdf.exists():
            info=read(stage/'proof'/(pid+'.json'))
            if info['url']!=url or info['sha256']!=hashlib.sha256(pdf.read_bytes()).hexdigest():raise ValueError('identity')
            with fitz.open(pdf) as doc:
                first=' '.join(clean(pg.get_text()) for pg in list(doc)[:2])
                print(pid,'pages',len(doc),'doi',bool(d.get('doi')) and d['doi'].casefold() in first.casefold(),'lead',first[:100],flush=True)
            n=extract(d,True,stage,stage)
            print('extracted',pid,n,flush=True)
        if staged.exists() and read(staged)['figures']:
            doc,_,_=validate(stage,d)
            print(pid,'page',doc['figures'][0]['page'],'changes',tuple(len(t) for t in updates(stage,d)))
            pairs.extend((doc,g) for g in doc['figures'])
    if pairs:sheet(pairs,a.sheet,6,7,202,114,storage=stage)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--select',action='store_true')
    parser.add_argument('--input',default='.')
    parser.add_argument('--ids',nargs='*')
    parser.add_argument('--sheet',default='editions')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--replace-crops',action='store_true')
    parser.add_argument('--reserve',type=float,default=11)
    parser.add_argument('--seconds',type=int,default=360)
    args=parser.parse_args()
    if not re.fullmatch('[a-zA-Z0-9_-]+',args.sheet):raise ValueError('tag')
    run(args)
