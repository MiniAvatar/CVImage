import argparse,collections,io,shutil,time,urllib.error
from shared import *
from catalogue import table
from continuations import source,fitz
from frames import render
from repair import repair,outside

def prepare(ids,limit):
    selected=collections.defaultdict(dict)
    size=0
    for fid in ids:
        if not re.fullmatch('c[a-f0-9]{12}-[A-Za-z0-9_]+',fid):raise ValueError('id')
        pid=fid.split('-')[0]
        doc=read(DATA/'records'/(pid+'.json'))
        proof=read(CACHE/'proof'/(pid+'.json'))
        if pid!=doc['id']or pid!=proof['id']or doc.get('subset')not in (None,'pdf-figure')or doc['digest']!=proof['sha256']or not doc['validation']['verified']:raise ValueError('source')
        f=next(f for f in doc['figures']if f['id']==fid)
        if doc.get('subset')and (f['source_hash']!=proof['sha256'] or f['source_id']!=proof['pdf']+'#page='+str(f['page'])):raise ValueError('figure source')
        if not selected[pid]:size+=proof['size']
        selected[pid][fid]=(proof,f['page'])
    if size>limit*2**20:raise ValueError('size')
    print(len(ids),'frames',len(selected),'verified files',round(size/2**20,2),'MiB',flush=True)
    return selected

def read_rules(name):
    result={}
    for fid,*values in table(name+'.tsv'):
        if fid in result:raise ValueError('repeated rule '+fid)
        result[fid]=[float(v)for v in values]
    return result

def run(a):
    if not 1<=len(a.ids)<=20 or not 1<=a.transfer<=160 or not 1<=a.mib<=24 or not 5<=a.reserve<=128 or not 10<=a.wait<=1800:raise ValueError('limits')
    queue=prepare(a.ids,a.transfer)
    if not a.fetch:return
    budget=a.mib*2**20
    def charge(amount):
        nonlocal budget
        if amount>budget or shutil.disk_usage(ROOT).free<amount+a.reserve*2**30:raise ValueError('reserve')
        budget-=amount
    target=ROOT/'qa'
    if target.resolve()!=target.absolute():raise ValueError('qa path')
    original=read_rules('page-crops')
    tasks={}
    start=0
    failed=0
    def stop():
        return any((LOG/(k+'.stop')).is_file()for k in ('all','recheck'))
    def apply():
        outside.update(read_rules('outside'))
        rules=read_rules('page-crops')
        removed={fid for fid,rule,*v in table('corrections.tsv') if rule=='omit'}
        for fid,(raw,page)in list(tasks.items()):
            if fid in removed:
                del tasks[fid]
                continue
            if fid not in rules:continue
            if fid in original:
                old=DATA/'trimmed'/(fid+'.json')
                if old.is_file():
                    prior=read(old)
                    if prior.get('trim')==rules[fid]and prior.get('outside')==outside.get(fid):continue
                    if prior.get('id')!=fid or prior.get('method')!='review'or prior.get('page')!=page:raise ValueError('unexpected edit')
            obj=repair(fid,rules[fid],True,raw,charge)
            if obj['page']!=page:raise ValueError('page')
            print('repaired',fid,obj['box'],obj['w'],obj['h'],flush=True)
            del tasks[fid]
            fitz.TOOLS.store_shrink(90)
    for pid,group in queue.items():
        if stop()or failed>=3:break
        charge(0)
        time.sleep(max(0,start-time.monotonic()))
        start=time.monotonic()+6
        proof=next(iter(group.values()))[0]
        try:
            raw=source(proof,True)
        except (ValueError,OSError,RuntimeError)as e:
            print('failed',pid,str(e)[:100],flush=True)
            failed+=1
            if isinstance(e,urllib.error.HTTPError)and e.code in (401,403,429,451):break
            continue
        with fitz.open(stream=raw,filetype='pdf')as doc:
            for page in sorted({p for info,p in group.values()}):
                pg=doc[page-1]
                if max(pg.rect.width,pg.rect.height)>1300:raise ValueError('page dimensions')
                buf=io.BytesIO()
                render(pg,1.55).save(buf,format='JPEG',quality=88)
                path=target/('recheck-'+pid+'-'+str(page)+'.jpg')
                if path.is_symlink():raise ValueError('qa link')
                charge(buf.tell()+8192)
                atomic(path,buf.getvalue())
                print('page',pid,page,tuple(pg.rect),flush=True)
            for fid,(info,page)in group.items():
                tasks[fid]=(raw,page)
        raw=None
        fitz.TOOLS.store_shrink(90)
        failed=0
        apply()
    until=time.monotonic()+a.wait
    while tasks and time.monotonic()<until and not stop():
        apply()
        if tasks:time.sleep(3)
    print('unresolved',sorted(tasks),'budget left',round(budget/2**20,2),'MiB',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('ids',nargs='+')
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--transfer',type=int,default=96)
    p.add_argument('--mib',type=int,default=12)
    p.add_argument('--reserve',type=float,default=7)
    p.add_argument('--wait',type=int,default=900)
    run(p.parse_args())
