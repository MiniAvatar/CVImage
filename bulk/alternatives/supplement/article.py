import csv,json,sys,os,time,gzip,shutil,http.client,hashlib,re
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime,timezone
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from intake import verify_url,PAGES,AGENT
from ijcv import index
LIMIT=22*1024**2
def check(n=0):
    if shutil.disk_usage(ROOT).free<10.5*2**30+n:raise SystemExit('disk paused')
    if sum(p.stat().st_size for p in ROOT.rglob('*')if p.is_file())+n>LIMIT:raise SystemExit('budget paused')
    if (ROOT/'pause').exists():raise SystemExit('paused')
def docs():
    ch=ROOT.parents[2]/'sources/versionaudit/changes.tsv'
    for r in csv.DictReader(ch.open(encoding='utf-8-sig'),delimiter='\t'):
        if r['id']not in ('cae8693883b57','c857aa5403edc','c1e7a01ababb0'):continue
        q={k:r[k]for k in ('id','venue','title','source','doi','authors')}
        yield dict(q,article='https://link.springer.com/article/'+q['doi'],year=int(r['year']),openalex=r['verification']if 'openalex.org/'in r['verification']else '')
def record(x):
    with (ROOT/'status.jsonl').open('a',encoding='utf8')as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
def fetch(r):
    check(2*1024**2)
    assert verify_url(r['article'])==PAGES
    con=http.client.HTTPSConnection(PAGES,timeout=22)
    try:
        con.request('GET',urlsplit(r['article']).path,headers={'User-Agent':AGENT,'Accept':'text/html','Accept-Encoding':'gzip'})
        resp=con.getresponse()
        q=dict(r,status=resp.status,at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        if resp.status in (403,429):
            record(q)
            (ROOT/'pause').write_text(str(resp.status),encoding='utf8')
            raise SystemExit('HTTP pause')
        if resp.status!=200:
            v=urlsplit(resp.getheader('Location',''))
            q.update(redirect_host=v.hostname,redirect_path=v.path,followed=False)
            record(q)
            print(r['id'],resp.status,v.hostname,v.path)
            return
        body=resp.read(2097153)
        if len(body)>2097152:raise ValueError('response size')
        raw=gzip.decompress(body)if resp.getheader('Content-Encoding')=='gzip'else body
        if b'citation_title'in raw and r['doi'].encode()in raw:
            file=ROOT/(r['id']+'.html.gz')
            file.write_bytes(gzip.compress(raw))
            q.update(file=file.name,sha256=hashlib.sha256(raw).hexdigest())
        record(q)
        print(q['id'],resp.status,len(raw),'file'in q)
    finally:con.close()
if __name__=='__main__':
    check()
    if not (ROOT/'ready.jsonl').exists():(ROOT/'ready.jsonl').write_bytes(b'')
    done={r['id']for r in map(json.loads,(ROOT/'status.jsonl').open(encoding='utf8'))}if (ROOT/'status.jsonl').exists()else set()
    for n,r in enumerate(x for x in docs()if x['id']not in done):
        if n:time.sleep(6.5)
        try:fetch(r)
        except Exception as e:
            record(dict(r,status='error',error=type(e).__name__))
            print(r['id'],repr(e)[:80])
