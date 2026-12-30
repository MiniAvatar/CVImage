import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from diagram import ROOT, PARQUET, SIZE
from read_public import STOP, UA

LOG = ROOT/'columns.jsonl'
PLAN = ROOT/'columns-pending.json'
LIMIT = 140000000
ORDER = [*range(40,65),66,*range(27,40),*range(27)]

def project(titles=False):
    import pyarrow.parquet as pq
    tail=(ROOT/'db3.prev').read_bytes()+(ROOT/'db3.tail').read_bytes()
    md=pq.read_metadata(io.BytesIO(tail))
    if md.num_rows!=57100 or md.num_row_groups!=74 or md.schema.names[9]!='decision' or md.schema.names[18]!='figure_caption':
        raise ValueError('unexpected metadata')
    for j in ORDER:
        g=md.row_group(j)
        first=g.column(0 if titles else 9)
        last=g.column(3 if titles else 18)
        start=first.dictionary_page_offset or first.data_page_offset
        end=(last.dictionary_page_offset or last.data_page_offset)+last.total_compressed_size
        path=ROOT/(f'group{j}.head' if titles else f'group{j}.cap')
        if (ROOT/f'group{j}.part').exists():
            continue
        if path.exists():
            if path.stat().st_size!=end-start:
                raise ValueError(path.name)
            continue
        yield dict(group=j,start=start,end=end,bytes=end-start,file=path.name)

def atomic(path,data):
    part=path.with_name(path.name+'.writing')
    with part.open('wb')as fp:
        fp.write(data)
        fp.flush()
        os.fsync(fp.fileno())
    part.replace(path)

def save_pending(pending,state):
    atomic(PLAN,json.dumps(dict(source=PARQUET,state=state,remaining=len(pending),bytes=sum(p['bytes']for p in pending),items=pending),indent=1).encode())

def event(kind,item,**details):
    data=dict(time=int(time.time()),event=kind,**item,**details)
    with LOG.open('a',encoding='utf8',newline='\n') as fp:
        fp.write(json.dumps(data,separators=(',',':'))+'\n')
    print(kind,item['group'],item['bytes'],details.get('code',''),flush=True)

class PublicHTTPS(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        target=urlsplit(newurl)
        host=target.hostname or ''
        if target.scheme!='https' or target.username or target.password or not (host=='huggingface.co' or host.endswith(('.hf.co','.huggingface.co'))):
            raise PermissionError('unexpected metadata host')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def get_title(item):
    start=item['start']
    end=item['end']
    size=end-start
    req=Request(PARQUET,headers={'Range':f'bytes={start}-{end-1}','User-Agent':UA,'Accept-Encoding':'identity'})
    try:
        with build_opener(PublicHTTPS).open(req,timeout=35) as response:
            if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{end-1}/{SIZE}':
                raise ValueError('unexpected title column range')
            body=bytearray()
            began=time.monotonic()
            while len(body)<=size:
                block=response.read(min(8192,size+1-len(body)))
                if not block:
                    break
                body.extend(block)
                time.sleep(max(0,began+len(body)/(160*1024)-time.monotonic()))
    except HTTPError as exc:
        event('failed',item,code=exc.code)
        if exc.code<500:
            raise PermissionError(f'HTTP {exc.code}') from None
        return False
    except (TimeoutError,ConnectionError,URLError) as exc:
        denied=re.search(r'\b(401|403|429|451)\b',str(exc))
        if denied:
            event('failed',item,code=int(denied[1]))
            raise PermissionError(f'HTTP {denied[1]}') from None
        event('failed',item,code=0,reason=type(exc).__name__)
        return False
    if len(body)!=size:
        event('failed',item,code=206,got=len(body))
        return False
    atomic(ROOT/item['file'],body)
    event('finished',item,code=206,digest=hashlib.sha256(body).hexdigest())
    return True

def get(item,standard_https=False):
    size=item['bytes']
    start=item['start']
    end=item['end']
    if not 0<=start<end<=SIZE or size!=end-start or size>1048576:
        raise ValueError('range budget')
    if sum(p.stat().st_size for p in ROOT.rglob('*')if p.is_file())+size>=LIMIT:
        raise RuntimeError('storage budget')
    if standard_https:
        return get_title(item)
    cmd=['curl.exe' if os.name=='nt' else 'curl','--disable','--proto','=https','--proto-redir','=https','--max-redirs','5','-sSfL','--include','--limit-rate','160k','-A',UA,'-H','Accept-Encoding: identity','--max-time','90','--connect-timeout','18','--max-filesize',str(size),'--range',f'{start}-{end-1}','-w','%{stderr}CVR%{http_code}',PARQUET]
    p=subprocess.run(cmd,capture_output=True,timeout=105)
    m=re.search(rb'CVR(\d{3})',p.stderr)
    code=int(m[1]) if m else 0
    head=p.stdout[:-size]
    body=p.stdout[-size:]
    fields=re.findall(rb'^content-range:[ \t]*([^\r\n]+)',head,re.I|re.M)
    cr=fields[-1].strip() if fields else b''
    if p.returncode or code!=206 or cr!=f'bytes {start}-{end-1}/{SIZE}'.encode() or len(body)!=size or not head.endswith(b'\r\n\r\n'):
        event('failed',item,code=code,returncode=p.returncode,got=len(body),range=cr.decode('ascii','replace'))
        if code in (401,403,429,451) or p.returncode==22 and code!=0 and code<500:
            raise PermissionError(f'HTTP {code}')
        if code==206 and p.returncode==0:
            raise RuntimeError('content-range verification failed')
        return False
    atomic(ROOT/item['file'],body)
    event('finished',item,code=code,digest=hashlib.sha256(body).hexdigest())
    return True

def run(titles=False):
    if PLAN.is_file() and json.loads(PLAN.read_bytes())['state'].startswith('denied'):
        raise PermissionError('previous HTTP denial; hold further downloads')
    if titles and any(project()):
        raise ValueError('complete caption metadata before titles')
    pending=list(project(titles))
    save_pending(pending,'started')
    print('remaining',len(pending),sum(p['bytes']for p in pending),flush=True)
    attempts=0
    state='interrupted'
    try:
        while pending:
            if STOP.is_file():
                state='paused'
                break
            if get(pending[0],titles and attempts==0):
                pending.pop(0)
                save_pending(pending,'running')
                attempts=0
                if pending:
                    time.sleep(4.5)
            else:
                attempts+=1
                if attempts>=3:
                    state='retry_later'
                    break
                time.sleep(20*attempts)
        if not pending:
            state='done'
    except PermissionError as e:
        state='denied '+str(e)
        raise
    finally:
        save_pending(pending,state)
        print(state,len(pending),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--titles',action='store_true')
    run(parser.parse_args().titles)
