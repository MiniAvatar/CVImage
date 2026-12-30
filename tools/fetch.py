import argparse, base64, concurrent.futures, io, time, os, shutil, ssl, threading, urllib.request, urllib.error
from urllib.parse import urlsplit
from shared import *

hosts={'arxiv.org','storage.googleapis.com','raw.githubusercontent.com','proceedings.mlr.press','proceedings.neurips.cc','papers.nips.cc','proceedings.iclr.cc','openreview.net','www.ijcai.org','ijcai.org','ojs.aaai.org','www.jmlr.org','jmlr.org','aclanthology.org','proceedings.nips.cc'}
local=threading.local()
lock=threading.Lock()
next_at={}
blocked={'openreview.net'}
pdfdir=CACHE/'pdf'
pdfdir.mkdir(exist_ok=True)
receipts=CACHE/'proof'
maxsize=62*1024**2
sslctx=ssl.create_default_context()
edition_sources={
    'https://www.jdl.link/doc/2011/20251215_DiffAct_Diffusion_Action_Segmentation.pdf',
    'https://westminsterresearch.westminster.ac.uk/id/eprint/33435/1/selfplay_seg_manuscript-3.pdf',
    'https://chengwei-zheng.github.io/pdf/EditableNeRF_TPAMI.pdf',
    'https://orca.cardiff.ac.uk/id/eprint/177906/1/DeferredGS_TPAMI%20%282%29.pdf'
}

def allow(url):
    u=urlsplit(url)
    if url in edition_sources:return True
    return u.scheme=='https' and u.netloc in hosts and (u.netloc!='storage.googleapis.com' or u.path.startswith('/arxiv-dataset/arxiv/arxiv/pdf/')) and (u.netloc!='raw.githubusercontent.com' or u.path.startswith('/mlresearch/'))

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allow(newurl):raise ValueError('non-public redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def get(url,seconds=430,folder=pdfdir,rate=0):
    if not hasattr(local,'opener'):
        local.opener=urllib.request.build_opener(Redirect(),urllib.request.HTTPSHandler(context=sslctx))
    temp=folder/(key(url)+'.part') if folder is not None else None
    saved=temp.stat().st_size if temp and temp.exists() else 0
    headers={'User-Agent':'CVImage/1.0 (open research figure catalogue)','Accept':'application/pdf'}
    if saved:headers['Range']='bytes='+str(saved)+'-'
    req=urllib.request.Request(url,headers=headers)
    with local.opener.open(req,timeout=40) as result:
        if result.getcode()!=206:saved=0
        elif not result.getheader('Content-Range','').startswith('bytes '+str(saved)+'-'):raise ValueError('range mismatch')
        size=int(result.getheader('Content-Length') or 0)
        if size+saved>maxsize:raise ValueError('size '+str(size+saved))
        n=saved
        start=time.monotonic()
        with (temp.open('ab' if saved else 'wb') if temp else io.BytesIO()) as out:
            while n<=maxsize:
                data=result.read(256*1024)
                if not data:break
                if not n and b'%PDF-' not in data[:1000]:raise ValueError('not PDF')
                out.write(data)
                n+=len(data)
                if rate:time.sleep(max(0,start+(n-saved)/rate-time.monotonic()))
                if time.monotonic()-start>seconds:raise TimeoutError('transfer')
            if not temp:raw=out.getvalue()
        if size and size+saved!=n:raise ValueError('Content-Length mismatch')
        if temp:raw=temp.read_bytes()
        if n>maxsize or n<12000 or b'%%EOF' not in raw[-4100:]:raise ValueError('truncated or oversized PDF')
        receipt=re.search(r'md5=([\w/+]+={0,2})',result.getheader('x-goog-hash',''))
        if receipt and base64.b64encode(hashlib.md5(raw).digest()).decode()!=receipt[1]:
            raise ValueError('archive MD5 mismatch')
        version=re.search(r'(\d{4}\.\d{4,5}v\d+)\.pdf',result.getheader('Content-Disposition',''))
        return raw,version[1] if version else '',temp

def fetch(d,a):
    if (LOG/(a.name+'.stop')).exists():return 'stop'
    pid=d['id']
    if not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
    storage=getattr(a,'storage',CACHE)
    folder=storage/'pdf'
    folder.mkdir(parents=True,exist_ok=True)
    pdf=folder/(pid+'.pdf')
    proof=storage/'proof'/(pid+'.json')
    restore=getattr(a,'restore',False)
    record=(DATA/'records' if storage==CACHE else storage)/(pid+'.json')
    if pdf.exists() and proof.exists():return 'skip'
    if not restore and record.exists() and not (getattr(a,'promote',False) and read(record).get('subset')):return 'skip'
    if restore and (not proof.is_file() or read(proof)['url']!=d['pdf']):raise ValueError('unverified restore '+pid)
    for url in dict.fromkeys([d.get('pdf')]+(d.get('alternates') or [])):
        if not url or not allow(url):continue
        host=urlsplit(url).netloc
        with lock:
            if host in blocked:continue
            t=time.monotonic()
            start=max(t,next_at.get(host,0))
            next_at[host]=start+(3.6 if host=='arxiv.org' else 2.5)
        time.sleep(max(0,start-t))
        if host in blocked:continue
        if shutil.disk_usage(ROOT).free<a.reserve*1024**3:raise RuntimeError('disk reserve')
        if (LOG/(a.name+'.stop')).exists():return 'stop'
        info=dict(id=pid,url=url,time=int(time.time()))
        try:
            data,version,temp=get(url,getattr(a,'seconds',430),folder)
            if host=='storage.googleapis.com':version=url.rsplit('/',1)[-1][:-4]
            if d.get('reviewed_version') and version and d['reviewed_version']!=version:raise ValueError('version mismatch')
            info.update(status=200,size=len(data),sha256=hashlib.sha256(data).hexdigest(),end=int(time.time()),pdf='https://arxiv.org/pdf/'+version if version else url)
            if restore and info['sha256']!=read(proof)['sha256']:raise ValueError('source PDF changed')
            temp.replace(pdf)
            if not restore:save(proof,info)
        except urllib.error.HTTPError as e:
            info.update(status=e.code)
            if e.code in (401,403,429,451):
                with lock:blocked.add(host)
        except Exception as e:
            info.update(status='failed',error=str(e)[:145])
        with lock:
            with (LOG/(a.name+'.jsonl')).open('a',encoding='utf8') as f:f.write(pack(info)+'\n')
            if not getattr(a,'quiet',False):print(pid,host,info['status'],info.get('size',info.get('error','')),flush=True)
        if info['status']==200:return 'ok'
    return 'missing'

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('queue',type=Path)
    ap.add_argument('--reserve',type=float,default=12)
    ap.add_argument('--name',default='pilot')
    ap.add_argument('--restore',action='store_true')
    ap.add_argument('--promote',action='store_true')
    ap.add_argument('--workers',type=int,default=2,choices=[1,2,3])
    a=ap.parse_args()
    if not re.fullmatch('[a-z0-9_-]+',a.name):raise ValueError()
    docs=list(rows(a.queue))
    print('queue',len(docs))
    with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
        from collections import Counter
        print(Counter(pool.map(lambda r:fetch(r,a),docs)),blocked)
