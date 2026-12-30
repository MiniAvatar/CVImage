import argparse,collections,csv,gzip,io,shutil
from urllib.parse import urlsplit
from shared import *
import early
from fetch import allow,blocked
from unify import transfer,balanced,load_ax,good_ax

BASE=ROOT/'sources'/'coverageaudit'

def tab(file):
    with (BASE/(file+'.tsv')).open(encoding='utf-8-sig') as src:return list(csv.DictReader(src,delimiter='\t'))

def input_file(name):
    raw=BASE/(name+'.jsonl.gz')
    return raw if raw.is_file()else BASE/(name+'-index.jsonl.gz')

def compact_inputs():
    for name in ('recover','early'):
        out=io.BytesIO()
        with gzip.open(BASE/(name+'.jsonl.gz'),'rt',encoding='utf8')as src,gzip.GzipFile(fileobj=out,mode='wb',mtime=0)as stream:
            for line in src:
                row=json.loads(line)
                row['initial_tasks']=standard(row)['tasks']
                row.pop('abstract',None)
                stream.write((pack(row)+'\n').encode())
        atomic(BASE/(name+'-index.jsonl.gz'),out.getvalue())

def records(name,path=None):
    collection={}
    with gzip.open(path or input_file(name),'rt',encoding='utf8')as src:
        for item in map(standard,map(json.loads,src)):
            if 'initial_tasks'in item:item['tasks']=item.pop('initial_tasks')
            if item['id'] in collection:raise ValueError('duplicate input '+item['id'])
            collection[item['id']]=item
    for line in tab(name):
        item=collection.pop(line['id'])
        compare(item,line)
        if not item['authors'] or not item['source'].startswith('https://'):raise ValueError(item['id'])
        if line.get('kind')=='ijcai':
            num=int(line['index'])
            year=item['year']
            if not ((year==2024 and 840<=num<=865) or (year==2025 and 1115<=num<=1139)):raise ValueError('proceedings number')
            if not item['source'].endswith('/'+str(num)):raise ValueError('mismatched article number')
            root='https://ijcai.org/proceedings/'+str(year)+'/'
            item.update(source=root+str(num),pdf=root+str(num).zfill(4)+'.pdf',alternates=[])
        item['tasks']=more_topics(item['tasks'],line['task'])
        item['curated_task']=line['task']
        yield item
    if collection:raise ValueError('unmatched selection')

def compare(d,r):
    if (d['id'],d['venue'],d['year'],norm(d['title']))!=(r['id'],r['venue'],int(r['year']),norm(r['title'])):raise ValueError('title mismatch '+r['id'])

def more_topics(values,new):
    return list(dict.fromkeys([new]+[s for s in values if s!='视觉学习']))

def write_table(name,records):
    def row(fields):
        if any(not s or any(t in s for t in '\n\r\t') for s in fields):raise ValueError(fields)
        return '\t'.join(fields)+'\n'
    atomic(DATA/(name+'.tsv'),''.join(row(r)for r in records).encode())

def extend(path,docs):
    ids={d['id']for d in rows(path)}
    updates=[pack(d)+'\n' for d in docs if d['id']not in ids]
    if not updates:return
    with path.open('rb+')as f:
        f.seek(-1,2)
        if f.read(1)!=b'\n':raise ValueError('incomplete queue')
        f.write(''.join(updates).encode())

def prepare(apply=False):
    known={d['id']:d for d in rows(DATA/'candidates.jsonl')}
    claims=early.supplement()
    extra=list(records('recover'))+list(records('early'))
    ids={d['id']for d in extra}
    if len(ids)!=len(extra):raise ValueError('duplicate paper')
    prior={}
    for d in list(known.values())+extra:
        for k in ('doi','title','arxiv','source'):
            if not d.get(k):continue
            if k=='source' and d[k]=='https://2026.acmmm.org/site/technical-programme.html':continue
            token=k,norm(d[k]) if k=='title' else d[k].casefold().rstrip('/')
            other=prior.setdefault(token,d['id'])
            if other!=d['id'] and (d['id'] in ids or other in ids):raise ValueError((k,d['id'],other))
    ax=load_ax({d['arxiv']for d in extra if good_ax(d.get('arxiv'))})
    topics=[]
    events=[]
    aliases=[]
    for d in extra:
        if d['id'] in known:compare(known[d['id']],d)
        if d['year']==2027:
            r=claims[d['id']]
            if d['announcement']!=r['declaration'] or d['public_by']!=r['available_by']:raise ValueError('announcement '+d['id'])
            early.sync(d,claims)
            d['version']='arXiv'
            d['alternates']=[]
            d['links']=[d['pdf']]
        else:transfer(d,ax)
        if d.get('abstract'):d['abstract']=d['abstract'][:1000]
        topics.append([d['id'],d['curated_task']])
    for r in tab('tasks'):
        compare(known[r['id']],r)
        topics.append([r['id'],r['tasks']])
    for r in tab('aliases'):
        compare(known[r['id']],r)
        aliases.append([r['id'],r['display_title'],r['alias'],r['source']])
    for r in tab('material_links'):
        current=known[r['id']]
        compare(current,r)
        if not r['poster'] and not r['slides']:raise ValueError('no materials')
        allowed={'ICML':'icml.cc','ICCV':'iccv.thecvf.com','CVPR':'cvpr.thecvf.com','NeurIPS':'neurips.cc'}[r['venue']]
        for field in ('official','poster','slides'):
            if not r[field]:continue
            url=urlsplit(r[field])
            if url.scheme!='https' or url.netloc!=allowed:raise ValueError(r[field])
        events.append([r['id'],r['official'],r['poster'] or '-',r['slides'] or '-'])
    eligible=balanced([d for d in extra if any(allow(u) and urlsplit(u).netloc not in blocked for u in [d.get('pdf')]+d.get('alternates',[]) if u)])
    print('found',len(extra),'new',len(ids-set(known)),'eligible',len(eligible),'by venue',collections.Counter(d['venue']for d in eligible))
    print('events',len(events),'topic hints',len(topics),'aliases',len(aliases),'early',len(claims))
    if not apply:return
    if shutil.disk_usage(ROOT).free<8*2**30:raise SystemExit('space')
    write_table('topic-hints',topics)
    write_table('event-links',events)
    write_table('aliases',aliases)
    dump(DATA/'additions.jsonl',eligible)
    extend(DATA/'candidates.jsonl',extra)
    extend(DATA/'pdf-plan.jsonl',eligible)
    if any('id' not in d for d in rows(DATA/'additions.jsonl')):raise ValueError('queue')
    if {d['id']for d in rows(DATA/'candidates.jsonl')if d['year']==2027}!=set(early.evidence()):raise ValueError('version audit')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--metadata-only',action='store_true')
    args=parser.parse_args()
    if args.metadata_only:compact_inputs()
    else:prepare(args.apply)
