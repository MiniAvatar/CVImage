import argparse,collections,os,shutil,time,urllib.error
from urllib.parse import urlsplit
from shared import *
from catalogue import table
from fetch import get,allow,blocked
from extract import extract,fitz
from expand import log

class Capacity(Exception):
    pass

def used(n):
    return ((n+4095)//4096)*4096

def make(tag,ids,host_filter):
    from unify import load_ax,transfer
    result=[]
    skip={p for p,rule,*rest in table('papers.tsv')if rule in ('omit','hold')}
    skip.update(p for p,*_ in table('editions.tsv'))
    wanted=set(ids)
    atlas={k:v for k,v in read(DATA/'atlas-versions.json').items() if v['pid'] in wanted and v.get('checked') and v['matched']>=2}
    ax=load_ax(set(atlas))
    for d in rows(DATA/'candidates.jsonl'):
        pid=d['id']
        if pid not in wanted or pid in skip:continue
        old=read(DATA/'records'/(pid+'.json'))
        if not old.get('subset'):continue
        ref=old.get('arxiv')
        if not d.get('pdf') and old.get('subset')=='fig1' and ref in atlas and atlas[ref]['pid']==pid and ref in ax:
            d.update(arxiv=ref,atlas_title=atlas[ref]['title'],atlas_authors=atlas[ref]['authors'])
            transfer(d,ax)
        urls=[u for u in [d['pdf']]+d.get('alternates',[]) if u and allow(u) and urlsplit(u).netloc not in blocked and urlsplit(u).netloc in host_filter]
        if urls:
            urls.sort(key=lambda url:host_filter.index(urlsplit(url).netloc))
            result.append(dict(d,pdf=urls[0],alternates=urls[1:]))
        else:print('unavailable',pid)
    result.sort(key=lambda r:ids.index(r['id']))
    dump(DATA/(tag+'.jsonl'),result)
    return result

def run(a):
    if not re.fullmatch('[a-z0-9_]+',a.name):raise ValueError(a.name)
    journal=LOG/(a.name+'.jsonl')
    stage=CACHE/'upgrade'/a.name
    if stage.resolve()!=stage.absolute():raise ValueError('stage')
    if a.prepare:
        if (DATA/(a.name+'.jsonl')).exists():raise ValueError('existing queue')
        items=make(a.name,[d['id']for d in rows(a.prepare)],a.hosts)
    else:items=list(rows(DATA/(a.name+'.jsonl')))
    print('available',len(items),collections.Counter(urlsplit(d['pdf']).netloc for d in items),flush=True)
    if not a.fetch:return
    if not 1<=a.limit<=100 or not 1<=a.mib<=256:raise ValueError('limits')
    if a.first_only or a.same_number:
        if a.mib>3 or a.limit>5 or a.reserve<7:raise ValueError('single-figure limits')
    elif a.reserve<8:raise ValueError('limits')
    if a.reserve<9 and (a.mib>18 or a.limit>8):raise ValueError('small recovery batch only')
    budget=a.mib*2**20-sum(used(f.stat().st_size) for f in stage.rglob('*') if f.is_file())-512*1024
    done={ev['id'] for ev in rows(journal) if ev['event']in ('ok','empty','verify','blocked')}
    targets=[d for d in items if d['id'] not in done and (not a.ids or d['id'] in a.ids)]
    def allocate(*sizes):
        nonlocal budget
        cost=sum(used(size) for size in sizes)
        if budget<cost or shutil.disk_usage(ROOT).free-cost-65536<a.reserve*2**30:raise Capacity()
        budget-=cost
    after=0
    failed=0
    for d in targets[:a.limit]:
        pid=d['id']
        if not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
        if any((LOG/(n+'.stop')).exists()for n in ('all',a.name)):break
        previous=read(DATA/'records'/(pid+'.json'))
        if not previous.get('subset'):continue
        target=None
        if a.same_number:
            if len(previous['figures'])!=1:raise ValueError('single figure required '+pid)
            target=previous['figures'][0]['num']
            if not re.fullmatch('[1-9][0-9]{0,2}',target)or previous['figures'][0]['id']!=pid+'-'+target:raise ValueError('unknown figure '+pid)
        if (stage/(pid+'.json')).is_file():continue
        try:allocate(0)
        except Capacity:break
        url=d['pdf']
        if not allow(url) or urlsplit(url).netloc in blocked:continue
        pending={}
        def emit(path,body):
            if not path.is_relative_to(stage) and path!=LOG/'verify'/(pid+'.json'):raise ValueError('output path')
            if path.parent.resolve()!=path.parent.absolute() or path in pending or path.is_symlink():raise ValueError('output path')
            if path.exists() and path.read_bytes()!=body:raise ValueError('staging conflict '+path.name)
            pending[path]=body
        try:
            time.sleep(max(0,after-time.monotonic()))
            allocate(0)
            after=time.monotonic()+5
            info=dict(id=pid,url=url,time=int(time.time()))
            raw,ver,_=get(url,480,None,500*1024)
            if urlsplit(url).netloc=='storage.googleapis.com':ver=url.rsplit('/',1)[-1][:-4]
            pdf='https://arxiv.org/pdf/'+ver if ver else url
            info.update(status=200,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),end=int(time.time()),pdf=pdf)
            proof=stage/'proof'/(pid+'.json')
            if proof.exists():
                previous=read(proof)
                if any(info[k]!=previous.get(k) for k in ('id','url','pdf','size','sha256')):raise ValueError('receipt mismatch')
                info=previous
            else:
                allocate(len(pack(info).encode()))
                emit(proof,pack(info).encode())
            n=extract(d,True,stage,stage,raw,allocate,receipt=info,emit=emit,first_only=a.first_only,only_number=target)
            del raw
            if n=='verify':
                for p,data in pending.items():
                    if p.is_relative_to(LOG):allocate(len(data))
            cost=sum(used(len(body))for body in pending.values())
            if shutil.disk_usage(ROOT).free-cost-65536<a.reserve*2**30:raise Capacity()
            for p in sorted(pending,key=lambda path:2 if path==stage/(pid+'.json')else 1 if path==proof else 0):
                if not p.exists():atomic(p,pending[p])
            pending.clear()
            fitz.TOOLS.store_shrink(80)
            event=dict(id=pid,event='ok' if n.isdigit() else n,count=int(n)if n.isdigit()else 0,sha256=info['sha256'],pdf=pdf)
            log(journal,event)
            failed=0
            print(pid,n,'left',round(budget/2**20,2),'MiB',flush=True)
        except Capacity:
            print('space reserved at',pid,flush=True)
            break
        except (OSError,ValueError,RuntimeError) as e:
            deny=isinstance(e,urllib.error.HTTPError) and e.code in (401,403,429,451)
            log(journal,dict(id=pid,event='blocked' if deny else 'error',url=url,message=str(e)[:110]))
            failed+=1
            print(pid,str(e)[:90],flush=True)
            if deny or failed>=3:break

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    p.add_argument('--prepare',type=Path)
    p.add_argument('--hosts',nargs='+',default=['storage.googleapis.com','proceedings.iclr.cc','arxiv.org'])
    p.add_argument('--fetch',action='store_true')
    choice=p.add_mutually_exclusive_group()
    choice.add_argument('--first-only',action='store_true')
    choice.add_argument('--same-number',action='store_true')
    p.add_argument('--ids',nargs='*')
    p.add_argument('--mib',type=int,default=40)
    p.add_argument('--reserve',type=float,default=10)
    p.add_argument('--limit',type=int,default=32)
    run(p.parse_args())
