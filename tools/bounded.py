import argparse,collections,os,shutil,time,urllib.error
from shared import *
from catalogue import table
from expand import host,options,log
from extract import extract,fitz,records
from fetch import get,blocked,receipts
from recover import used,Capacity

def candidates(a,journal):
    skip={s['id']for s in rows(journal)if s['event']not in ('pending','error')}
    skip.update(pid for pid,rule,*_ in table('papers.tsv')if rule in ('omit','hold'))
    skip.update(pid for pid,*_ in table('editions.tsv'))
    skip.update(d['id']for d in rows(DATA/'pilot.jsonl'))
    current={d['id']:(d['venue'],d['year'],norm(d['title'])) for d in rows(DATA/'candidates.jsonl')}
    for d in rows(a.queue):
        pid=d['id']
        if not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
        if pid in skip or d.get('art') or current.get(pid)!=(d['venue'],d['year'],norm(d['title'])):continue
        if a.venues and d['venue']not in a.venues or a.years and d['year']not in a.years:continue
        if any((folder/(pid+'.json')).exists()for folder in (records,receipts,LOG/'verify')):continue
        opts=[u for u in options(d,set())if host(u)in a.hosts]
        if not opts:continue
        url=opts[0]
        skip.add(pid)
        yield d,url

def run(a):
    if not re.fullmatch('[a-z0-9_]+',a.name)or not 1<=a.limit<=500 or not 3<=a.mib<=512 or a.reserve<9:raise ValueError('limits')
    journal=LOG/(a.name+'-paper.jsonl')
    stop=[LOG/(n+'.stop')for n in ('all','expand',a.name)]
    todo=list(candidates(a,journal))
    print('eligible',len(todo),dict(collections.Counter(host(u)for d,u in todo)),flush=True)
    if not a.fetch:return
    budget=a.mib*2**20-65536-2048*a.limit
    reserve=int(a.reserve*2**30)
    stats=collections.Counter()
    next_start=0
    failures=0
    for d,url in todo[:a.limit]:
        pid=d['id']
        if any(p.exists()for p in stop) or host(url)in blocked:break
        time.sleep(max(0,next_start-time.monotonic()))
        if budget<=0 or shutil.disk_usage(ROOT).free<reserve+65536:break
        next_start=time.monotonic()+6
        pending={}
        cost=0
        raw=None
        def stage(path,body):
            nonlocal cost
            if not path.is_relative_to(ROOT)or path.parent.resolve()!=path.parent.absolute() or path in pending:raise ValueError('destination')
            if path.exists():
                if path.is_symlink()or path.read_bytes()!=body:raise ValueError('existing '+path.name)
                return
            cost+=used(len(body))
            if cost>min(budget,32*2**20):raise Capacity()
            pending[path]=body
        try:
            info=dict(id=pid,url=url,time=int(time.time()))
            raw,version,_=get(url,480,None,480*1024)
            if host(url)=='storage.googleapis.com':version=url.rsplit('/',1)[-1][:-4]
            if d.get('reviewed_version')and version and version!=d['reviewed_version']:raise ValueError('version mismatch')
            info.update(status=200,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),end=int(time.time()),pdf='https://arxiv.org/pdf/'+version if version else url)
            n=extract(d,raw=raw,receipt=info,emit=stage)
            if n=='cached':continue
            if n not in ('verify','empty')and not n.isdigit():raise ValueError(n)
            proof=receipts/(pid+'.json')
            stage(proof,pack(info).encode())
            record=records/(pid+'.json')
            event=dict(id=pid,event='ok'if n.isdigit()else n,venue=d['venue'],year=d['year'],host=host(url),sha256=info['sha256'],pdf=len(raw),figs=int(n)if n.isdigit()else 0,transient=True)
            if record in pending:
                figures=json.loads(pending[record])['figures']
                event.update(images=sum(f['bytes']+f['tb']for f in figures),methods=sum(f['category']=='方法主图'and not f['risk']for f in figures),risks=sum(bool(f['risk'])for f in figures))
            if shutil.disk_usage(ROOT).free<reserve+cost+65536:raise Capacity()
            if record.exists()or proof.exists():continue
            for path in sorted(pending,key=lambda p:2 if p==record else 1 if p==proof else 0):
                if path.exists():raise ValueError('conflict '+path.name)
                atomic(path,pending[path])
                budget-=used(len(pending[path]))
            log(journal,event)
            stats[event['event']]+=1
            stats['figures']+=event['figs']
            failures=0
            print(pid,n,'left',round(budget/2**20,2),'MiB',flush=True)
        except Capacity:
            print('reserved at',pid,flush=True)
            break
        except (ValueError,OSError,RuntimeError)as e:
            code=getattr(e,'code',0)
            state='blocked'if code in (401,403,429,451)else 'missing'if code in (404,410)else 'error'
            log(journal,dict(id=pid,event=state,host=host(url),error=str(e)[:140]))
            stats[state]+=1
            failures+=1
            print(pid,state,str(e)[:90],flush=True)
            if state=='blocked'or failures>=3:break
        finally:
            raw=None
            pending.clear()
            fitz.TOOLS.store_shrink(90)
    print('finished',dict(stats),round(shutil.disk_usage(ROOT).free/2**30,3),'GiB',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('queue',type=Path)
    p.add_argument('--name',required=True)
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--venues',nargs='*')
    p.add_argument('--years',nargs='*',type=int)
    p.add_argument('--hosts',nargs='+',required=True)
    p.add_argument('--reserve',type=float,required=True)
    p.add_argument('--mib',type=int,required=True)
    p.add_argument('--limit',type=int,required=True)
    run(p.parse_args())
