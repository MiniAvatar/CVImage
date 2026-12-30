import argparse, concurrent.futures, collections, datetime, os, shutil, time, urllib.parse
from shared import *
from fetch import fetch, allow, blocked, pdfdir, receipts, next_at
from extract import process,records
from catalogue import table

def host(url):
    return urllib.parse.urlsplit(url).netloc

def log(path,data):
    with path.open('a',encoding='utf8') as f:f.write(pack(dict(data,time=int(time.time())))+'\n')

def options(d,exclude):
    return [u for u in dict.fromkeys([d['pdf']]+d.get('alternates',[])) if u and allow(u) and host(u) not in blocked|exclude]

def ingest(d,a):
    pid=d['id']
    pdf=pdfdir/(pid+'.pdf')
    record=records/(pid+'.json')
    status=process(d,False,quiet=True)
    if not status.isdigit():return dict(id=pid,event=status)
    out=read(record)
    info=read(receipts/(pid+'.json'))
    files=[(CACHE/k/pid[1:3]/(f['id']+'.webp'),f[k]) for f in out['figures'] for k in ('full','thumb')]
    if info['sha256']!=out['digest'] or not out['validation']['verified']:raise ValueError('invalid verification '+pid)
    for source,code in files:
        if hashlib.sha256(source.read_bytes()).hexdigest()[:16]!=code:raise ValueError('saved image changed '+pid)
    quality=[g for g in out['figures'] if not g['risk'] and g['category']=='方法主图']
    result=dict(id=pid,event='ok',venue=d['venue'],year=d['year'],host=host(info['url']),sha256=info['sha256'],pdf=info['size'],images=sum(f['tb']+f['bytes'] for f in out['figures']),figs=len(out['figures']),methods=len(quality),risks=sum(bool(f['risk']) for f in out['figures']))
    keep=any(set(f['risk'])&{'top','column','base'} and f['method']=='text' and (f['w']/f['h']>4.1 or f['category']=='方法主图') for f in out['figures'])
    if a.transient and not keep and pid not in a.pilot and pdf.resolve().parent==pdfdir.resolve() and pdf.exists() and not pdf.is_symlink() and info['pdf'].startswith('https://') and record.is_file():
        pdf.unlink()
        result['transient']=True
    return result

def run(a):
    a.pilot={d['id'] for d in rows(DATA/'pilot.jsonl')}
    a.quiet=True
    journal=LOG/(a.name+'-paper.jsonl')
    finish={d['id'] for d in rows(journal) if d['event'] not in ('stop','pending','skip')}
    stop={LOG/(n+'.stop') for n in ('all','expand',a.name)}
    delayed=set(a.exclude)
    if a.until:
        end=datetime.datetime.fromisoformat(a.until.replace('Z','+00:00')).timestamp()
    else:end=time.time()+a.hours*3600
    todo=[]
    current={r['id']:(r['venue'],r['year']) for r in rows(DATA/'candidates.jsonl')}
    skip={pid for pid,rule,*rest in table('papers.tsv') if rule in ('omit','hold')}
    skip.update(pid for pid,*_ in table('editions.tsv'))
    for d in rows(a.queue):
        if d['id'] in skip or current.get(d['id'])!=(d['venue'],d['year']):continue
        if d['id'] in a.pilot or d.get('art') or d['id'] in finish or (records/(d['id']+'.json')).exists():continue
        if a.venues and d['venue'] not in a.venues:continue
        if a.years and d['year'] not in a.years:continue
        if not options(d,delayed):continue
        todo.append(d)
        if len(todo)>=a.limit:break
    stats=collections.Counter()
    total=0
    processed=0
    active={}
    counts=collections.Counter()
    ready=collections.deque()
    def progress():
        nonlocal processed
        summary=dict(session=a.name,ok=stats['ok'],figs=total,start=len(finish),left=len(todo),status=dict(stats),active=list(counts.keys()),blocked=list(sorted(blocked)),free=round(shutil.disk_usage(ROOT).free/1024**3,2),time=int(time.time()))
        save(LOG/(a.name+'-current.json'),summary)
        if processed<6 or processed%20==0:print(pack(summary),flush=True)
    def conclude(event):
        nonlocal total,processed
        log(journal,event)
        stats[event['event']]+=1
        processed+=1
        total+=event.get('figs',0)
        progress()
    progress()
    stopping=False
    parked=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
        while todo or active or ready:
            free=shutil.disk_usage(ROOT).free
            low=free<a.reserve*1024**3
            drain=a.transient and free>=max(9.25,a.reserve-.25)*1024**3
            if low and not parked:
                parked=time.monotonic()
                print('waiting for disk reserve',flush=True)
            if not low:parked=0
            if not stopping and (time.time()>=end or any(p.exists() for p in stop) or low and time.monotonic()-parked>600):
                print('batch paused at boundary',flush=True)
                stopping=True
            if low and not stopping and not active and not ready:
                time.sleep(40)
                continue
            while todo and not stopping and not low and len(active)<a.workers and len(ready)<7:
                choice=None
                for i,d in enumerate(todo):
                    opt=options(d,delayed)
                    if not opt:
                        choice=(i,d,None)
                        break
                    target=host(opt[0])
                    if counts[target]<(a.archive if target=='storage.googleapis.com' else 1):
                        choice=(i,d,opt)
                        break
                if not choice:break
                i,d,opt=choice
                todo.pop(i)
                if not opt:
                    conclude(dict(id=d['id'],event='unavailable'))
                    continue
                target=host(opt[0])
                counts[target]+=1
                job=pool.submit(fetch,dict(d,pdf=opt[0],alternates=[]),a)
                active[job]=(d,target,opt)
            if ready and low and not drain and not active:
                if stopping:
                    for d in ready:log(journal,dict(id=d['id'],event='pending'))
                    break
                time.sleep(40)
                continue
            if ready and (not low or drain):
                d=ready.popleft()
                try:event=ingest(d,a)
                except Exception as e:event=dict(id=d['id'],event='error',error=str(e)[:160])
                conclude(event)
            elif active:concurrent.futures.wait(list(active),timeout=35,return_when=concurrent.futures.FIRST_COMPLETED)
            elif stopping:break
            for job in [j for j in active if j.done()]:
                d,target,opt=active.pop(job)
                counts[target]-=1
                if counts[target]<=0:del counts[target]
                try:status=job.result()
                except RuntimeError as e:
                    print(e,flush=True)
                    todo.insert(0,d)
                    if str(e)!='disk reserve':stopping=True
                    continue
                if status in ('ok','skip') and (pdfdir/(d['id']+'.pdf')).is_file():ready.append(d)
                elif status=='missing' and len(opt)>1:
                    d['pdf']=opt[1]
                    d['alternates']=opt[2:]
                    todo.insert(min(15,len(todo)),d)
                else:conclude(dict(id=d['id'],event=status,host=target))
            if stopping and not active and not ready:break
    progress()
    print('finished',pack(stats),'figures',total,'remaining',len(todo),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('queue',type=Path)
    ap.add_argument('--name',required=True)
    ap.add_argument('--reserve',type=float,default=13)
    ap.add_argument('--workers',type=int,default=4,choices=[1,2,3,4,5])
    ap.add_argument('--archive',type=int,default=2,choices=[1,2,3])
    ap.add_argument('--limit',type=int,default=500)
    ap.add_argument('--seconds',type=int,default=720)
    ap.add_argument('--hours',type=float,default=4)
    ap.add_argument('--until')
    ap.add_argument('--venues',nargs='+')
    ap.add_argument('--years',type=int,nargs='+')
    ap.add_argument('--exclude',nargs='*',default=[])
    ap.add_argument('--transient',action='store_true')
    a=ap.parse_args()
    if not re.fullmatch('[a-z0-9_-]+',a.name):ap.error('invalid batch name')
    run(a)
