import argparse,collections,csv,shutil,time
from shared import *
from catalogue import table,refine
from expand import log
from extract import extract,fitz,records
from fetch import get,allow,receipts,maxsize
from recover import used,Capacity

base=ROOT/'bulk'/'opportunities'
journal=LOG/'overview24-paper.jsonl'
licenses={'by4':'https://creativecommons.org/licenses/by/4.0','cc0':'https://creativecommons.org/publicdomain/zero/1.0'}

def available(pid):
    return not any((folder/(pid+'.json')).exists()for folder in (records,receipts,LOG/'verify'))

def queue():
    excluded={pid for pid,rule,*v in table('papers.tsv')if rule in ('hold','omit')}
    excluded.update(pid for pid,*_ in table('editions.tsv'))
    excluded.update(r['id']for r in rows(DATA/'pilot.jsonl'))
    excluded.update(r['id']for r in rows(journal)if r['event']not in ('error','budget'))
    checks={}
    with (base/'papers.tsv').open(encoding='utf-8-sig')as file:
        for r in csv.DictReader(file,delimiter='\t'):
            pid=r['pid']
            if r['check']!='candidate' or pid in excluded:continue
            if pid in checks or not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
            checks[pid]=r
    ready=[]
    for d in rows(DATA/'candidates.jsonl'):
        pid=d['id']
        item=checks.pop(pid,None)
        if not item or not available(pid)or d.get('art'):continue
        sig=key('\t'.join(d[k]for k in ('source','title','authors','arxiv','arxiv_license')))
        if sig!=item['signature'] or d['venue']!=item['venue']or d['year']!=2024:raise ValueError('changed metadata '+pid)
        if d['venue']=='CVPR':
            if not d['source'].startswith('https://openaccess.thecvf.com/content/CVPR2024/html/')or not d.get('official','').startswith('https://openaccess.thecvf.com/content/CVPR2024/papers/'):raise ValueError('CVF record '+pid)
        elif d['venue']not in ('ACM MM','TPAMI')or not d.get('doi')or d['source'].lower()!='https://doi.org/'+d['doi'].lower():raise ValueError('source '+pid)
        version=item['arxiv_revision']
        if not re.fullmatch(r'\d{4}\.\d{4,5}v[1-9]\d*',version)or version.split('v')[0]!=d['arxiv']:raise ValueError('archive '+pid)
        expected='https://storage.googleapis.com/arxiv-dataset/arxiv/arxiv/pdf/'+version[:4]+'/'+version+'.pdf'
        if not allow(expected)or expected!=d['pdf']or licenses[item['license_hint']]!=d['arxiv_license']:raise ValueError('license '+pid)
        ready.append((int(item['rank']),d,version))
    if checks:raise ValueError('missing candidate')
    return sorted(ready,key=lambda v:v[0])

def choose(doc):
    if doc['validation']['title_match']<.95 or doc['validation']['author_hits']<min(2,len(doc['authors'].split(','))):return None
    choices=[]
    for orig in doc['figures']:
        f=refine(dict(orig),doc['tasks'])
        if f['category']!='方法主图'or f['risk']or f.get('parent')or f['page']>9:continue
        if min(f['w'],f['h'])<140 or not 0.36<=f['w']/f['h']<=6.6:continue
        if re.search(r'(?i)\b(?:reprinted|copyright|reproduced|adapted from|image credit|courtesy of)\b|©',f['cap']):continue
        if not re.search(r'(?i)\b(?:framework|pipeline|overview|workflow|architecture|network|model|approach|method|system|flowchart)\b',f['cap'][:155]):continue
        choices.append(f)
    if not choices:return None
    return max(choices,key=lambda f:(f['quality']+min(13,f['rank'])*2,f['w']*f['h'],-f['page']))

def collect(d,version,raw,budget,reserve):
    pid=d['id']
    uri='https://arxiv.org/pdf/'+version
    proof=dict(id=pid,sha256=hashlib.sha256(raw).hexdigest(),size=len(raw),status=200,pdf=uri,url=d['pdf'],time=int(time.time()))
    pending={}
    allocated=0
    def check(*sizes):
        nonlocal allocated
        allocated+=sum(sizes)
        if allocated>24*2**20:raise ValueError('transient image budget')
        if shutil.disk_usage(ROOT).free<reserve+65536:raise Capacity()
    def stage(path,body):
        if path in pending:raise ValueError('repeated media')
        pending[path]=body
    count=extract(d,raw=raw,receipt=proof,allocate=check,emit=stage)
    result=dict(figs=0,sha256=proof['sha256'],pdf=len(raw),revision=version)
    if not count.isdigit():return dict(result,event=count),0
    record=records/(pid+'.json')
    doc=json.loads(pending[record])
    selected=choose(doc)
    if not selected:return dict(result,event='review',considered=int(count)),0
    fid=selected['id']
    if not re.fullmatch(pid+'-[A-Za-z0-9_]+',fid)or not selected.get('box'):raise ValueError('figure')
    selected.update(credit='arXiv PDF',source_id=uri+'#page='+str(selected['page']),source_hash=proof['sha256'])
    doc.update(subset='pdf-figure',figures=[selected],dropped=[])
    doc['validation'].update(scope='one method diagram',candidates=int(count),revision=version)
    blobs=[]
    for kind in ('thumb','full'):
        path=CACHE/kind/pid[1:3]/(fid+'.webp')
        data=pending[path]
        if hashlib.sha256(data).hexdigest()[:16]!=selected[kind]:raise ValueError('asset')
        blobs.append((path,data))
    blobs.extend([(receipts/(pid+'.json'),pack(proof).encode()),(record,pack(doc).encode())])
    cost=sum(used(len(blob))+4096 for path,blob in blobs)
    if cost>budget or shutil.disk_usage(ROOT).free<reserve+cost+65536:raise Capacity()
    if not available(pid):return dict(result,event='cached'),0
    for path,blob in blobs:
        if path.parent.resolve()!=path.parent.absolute()or not path.is_relative_to(ROOT)or path.is_symlink()or path.exists()and path.read_bytes()!=blob:raise ValueError('existing asset')
    for path,blob in blobs:
        if not path.exists():atomic(path,blob)
    return dict(result,event='ok',figs=1,fid=fid,considered=int(count),images=selected['bytes']+selected['tb']),cost

def run(a):
    if not 1<=a.limit<=96 or not 1<=a.mib<=16 or a.reserve<7.5 or not 62<=a.transfer_mib<=1200:raise ValueError('budget')
    todo=queue()
    batch=todo[:a.limit]
    print('eligible',len(todo),'selected',dict(collections.Counter(d['venue']for rank,d,v in batch)),flush=True)
    if not a.fetch:return
    budget=a.mib*2**20-65536-a.limit*4096
    reserve=int(a.reserve*2**30)
    remaining=a.transfer_mib*2**20
    failures=0
    start=0
    counts=collections.Counter()
    for rank,d,version in batch:
        if remaining<maxsize or budget<65536:break
        if any((LOG/(n+'.stop')).is_file()for n in ('all','overview24','expand')):break
        time.sleep(max(0,start-time.monotonic()))
        if shutil.disk_usage(ROOT).free<reserve+65536:break
        start=time.monotonic()+7
        pid=d['id']
        if not available(pid):continue
        raw=None
        try:
            raw,rev,_=get(d['pdf'],480,None,430*1024)
            remaining-=len(raw)
            if rev and rev!=version:raise ValueError('revision')
            event,cost=collect(d,version,raw,budget,reserve)
            budget-=cost
            failures=0
        except Capacity:
            print('reserved',pid,flush=True)
            break
        except (ValueError,RuntimeError,OSError)as e:
            if raw is None:remaining-=maxsize
            status=getattr(e,'code',None)
            event=dict(event='blocked'if status in (401,403,429,451)else 'error',error=str(e)[:150])
            failures+=1
        finally:
            raw=None
            fitz.TOOLS.store_shrink(90)
        log(journal,dict(event,id=pid,rank=rank,venue=d['venue'],year=d['year'],host='storage.googleapis.com'))
        counts[event['event']]+=1
        print(rank,pid,event['event'],event.get('fid',''),round(budget/2**20,2),'MiB remaining',flush=True)
        if event['event']=='blocked'or failures>=3:break
    print(dict(counts),'free',round(shutil.disk_usage(ROOT).free/2**30,3),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--limit',type=int,default=48)
    parser.add_argument('--mib',type=int,default=8)
    parser.add_argument('--reserve',type=float,default=8)
    parser.add_argument('--transfer-mib',type=int,default=640)
    run(parser.parse_args())
