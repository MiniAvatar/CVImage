import hashlib,sys,shutil,gzip,re,os,json,time,http.client,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import unquote,urlsplit,parse_qs
from datetime import datetime,timezone
from ijcv import DATA,ROOT,norm,require,SAMPLE,DOI_RE

PAGES='link.springer.com'
MEDIA='media.springernature.com'
AGENT='CVImage/1.0 (user-directed IJCV CC-BY figure indexing, Codex assisted)'
M=1024**2
MINFREE=11.5*1024*M
MAXUSED=173*M
BYTE_RATE=240*1024
last={}
rules={}
batches={}
queue=[json.loads(s)for s in (ROOT/'oa_queue.jsonl').read_text(encoding='utf8').splitlines()]
class Stopped(Exception):pass
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def log(status,**details):
    with (ROOT/'requests.jsonl').open('a',encoding='utf8')as f:
        f.write(json.dumps(dict(at=now(),status=status,**details),ensure_ascii=False)+'\n')
def save_bytes(p,b):
    temp=p.with_suffix(p.suffix+'.part')
    temp.write_bytes(b)
    temp.replace(p)
def storefile(name,rows):
    save_bytes(ROOT/name,''.join(json.dumps(x,ensure_ascii=False)+'\n'for x in rows).encode())
def digest(b):return hashlib.sha256(b).hexdigest()
def blocked(row):
    pid=row['id']
    if (DATA/'records'/(pid+'.json')).exists():return 'records'
    for path in [*sorted(DATA.glob('b-*.jsonl')),DATA/'art-plan.jsonl',ROOT.parent/'supplement/eligible.jsonl',DATA/'papers.tsv']:
        if not path.exists():continue
        stamp=path.stat().st_mtime_ns
        if path not in batches or batches[path][0]!=stamp:
            ids=set()
            with path.open(encoding='utf-8-sig')as f:
                for line in f:
                    if not line.strip():continue
                    if path.suffix=='.tsv':
                        a=line.split('\t')
                        if a[1]in ('omit','hold'):ids.add(a[0])
                        continue
                    x=json.loads(line)
                    if isinstance(x,list):ids.add(x[0])
                    else:
                        ids.update([x.get('id'),x.get('pid'),x.get('doi'),norm(x.get('title')or'')])
            batches[path]=(stamp,ids)
        if batches[path][1]&{pid,row['doi'],norm(row['title'])}:return path.name
    return ''
def verify_url(url):
    p=urlsplit(url)
    require(p.scheme=='https' and p.netloc in (PAGES,MEDIA)and not p.fragment,'unapproved site')
    if p.netloc==PAGES:require(re.fullmatch('/article/'+DOI_RE,p.path),'article URL')
    else:require(re.fullmatch('/lw1200/springer-static/image/art:'+DOI_RE+r'/MediaObjects/11263_\d{4}_\d+_Fig\d+_HTML\.(png|jpg|jpeg)',unquote(p.path))and not p.query,'media URL')
    f=ROOT/(p.netloc+'-robots.txt')
    if not f.is_file()or time.time()-f.stat().st_mtime>86400:raise Stopped('robots refresh required')
    if p.netloc not in rules:
        directives=[]
        current=''
        for line in f.read_text(encoding='utf8').splitlines():
            field,sep,v=line.partition(':')
            field=field.lower().strip()
            v=v.split('#')[0].strip()
            if field=='user-agent':
                current=v.casefold()
                if current=='cvimage':raise Stopped('new robots group, review required')
            if current=='*'and field in ('allow','disallow')and v:
                pattern='^'+re.escape(v.removesuffix('$')).replace(r'\*','.*')+('$'if v.endswith('$')else'')
                directives.append((len(v),field=='allow',re.compile(pattern)))
        rules[p.netloc]=directives
    matches=[(n,ok)for n,ok,pat in rules[p.netloc]if pat.match(p.path+('?'+p.query if p.query else''))]
    require(matches and max(matches)[1],'robots')
    return p.netloc
def freecheck(n=0):
    if (ROOT/'pause').exists():raise Stopped('pause file')
    if shutil.disk_usage(ROOT).free<MINFREE+n:raise Stopped('disk below threshold')
    if sum(p.stat().st_size for p in ROOT.rglob('*')if p.is_file())+n>MAXUSED:raise Stopped('workspace budget')
def wait(host):
    if (ROOT/('pause-'+host)).exists():raise Stopped(host+' paused')
    seconds=last.get(host,0)+(6.25 if host==MEDIA else 3.5)-time.monotonic()
    if seconds>0:time.sleep(seconds)
    last[host]=time.monotonic()
class PageRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,url):
        host=urlsplit(url).netloc
        if host==PAGES:
            verify_url(url)
            require(urlsplit(url).path==urlsplit(self.start).path,'different DOI')
        elif host=='idp.springer.com':
            u=urlsplit(url)
            target,=parse_qs(u.query)['redirect_uri']
            require(u.scheme=='https' and u.path in ('/authorize','/transit') and target.split('?')[0]==self.start,'unapproved redirect')
        else:raise ValueError('unexpected redirect '+host)
        wait(host)
        return super().redirect_request(req,fp,code,msg,headers,url)
def get(url,limit,pid,number=None):
    host=verify_url(url)
    freecheck(limit)
    wait(host)
    req=urllib.request.Request(url,headers={'User-Agent':AGENT,'Accept':'text/html' if host==PAGES else 'image/png, image/jpeg','Accept-Encoding':'gzip' if host==PAGES else 'identity'})
    handler=PageRedirect()
    handler.start=url
    opener=urllib.request.build_opener(handler)
    try:
        with opener.open(req,timeout=30)as resp:
            require(resp.status==200 and verify_url(resp.geturl())==host,'response')
            mime=resp.headers.get_content_type()
            require(mime in (['text/html']if host==PAGES else ['image/jpeg','image/png']),'content type')
            length=int(resp.getheader('Content-Length','0'))
            require(length<=limit,'length cap')
            buf=bytearray()
            start=time.monotonic()
            while True:
                b=resp.read(32768)
                if not b:break
                buf.extend(b)
                require(len(buf)<=limit,'body cap')
                target=len(buf)/BYTE_RATE-(time.monotonic()-start)
                if target>0:time.sleep(target)
            require(not length or len(buf)==length,'short response')
            if resp.getheader('Content-Encoding')=='gzip':
                require(host==PAGES,'binary compression')
                import io
                with gzip.GzipFile(fileobj=io.BytesIO(buf))as gz:
                    raw=gz.read(5*M+1)
                    require(len(raw)<=5*M,'HTML expansion cap')
            else:raw=bytes(buf)
            log(200,pid=pid,number=number,url=url,size=len(raw),sha256=digest(raw),wire=len(buf),mime=mime)
            return raw
    except urllib.error.HTTPError as e:
        if e.code in (403,429):
            save_bytes(ROOT/('pause-'+host),str(e.code).encode())
            log(e.code,pid=pid,number=number,url=url)
            raise Stopped(host+' HTTP '+str(e.code))
        raise
def pagepath(row):
    return ROOT/'sample.html'if row['id']==SAMPLE else ROOT/'articles'/(row['id']+'.html.gz')
def page(row):
    a=pagepath(row)
    return (gzip.decompress(a.read_bytes())if a.suffix=='.gz'else a.read_bytes())
def pages(limit=None):
    streak=0
    seen=0
    for r in queue:
        pid=r['id']
        if pagepath(r).exists()or blocked(r):continue
        if limit is not None and seen>=limit:break
        seen+=1
        try:
            raw=get(r['article'],3*M,pid)
            require(b'citation_title' in raw and r['doi'].encode()in raw,'not an article')
            save_bytes(pagepath(r),gzip.compress(raw,compresslevel=6,mtime=0))
            streak=0
            print(pid,len(raw),flush=True)
        except Stopped:raise
        except Exception as e:
            streak+=1
            print(pid,type(e).__name__,str(e)[:70],flush=True)
            log('page-error',pid=pid,reason=type(e).__name__+': '+str(e)[:105])
            if streak>=3:raise Stopped('consecutive page errors')
            time.sleep(7)
if __name__=='__main__':
    try:pages(int(sys.argv[1])if len(sys.argv)>1 else None)
    except Stopped as e:print('Paused',e)
