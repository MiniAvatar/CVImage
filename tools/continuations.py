import argparse,collections,gzip,io,ssl,time,urllib.request,urllib.error
from urllib.parse import urlsplit
from shared import *
from frames import lines_for,captions,fitz
from fetch import Redirect,allow,maxsize

saved=DATA/'continuations'
journal=LOG/'continuations.jsonl'
short=re.compile(r'(?i)(?:\b(?:to|of|the|is|and|with|both|in|on|as|for|showing|a|an|from|over|between|each|by|across|generated|are|we|which|proposed|using|shown|comparison|has|several|different)|[a-z]\-|,)$')
uncertain=re.compile(r'(?i)(?:\b(?:references|acknowledg(?:e)?ments|introduction|related work)\b.{0,4}$|\s(?:figure|table|algorithm)\s+\d+[\.:]\s+[A-Z]|\s{2,}|\ufffd)')
opener=urllib.request.build_opener(Redirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
fitz.TOOLS.mupdf_display_errors(False)
fitz.TOOLS.mupdf_display_warnings(False)

def source(info,remote):
    path=CACHE/'pdf'/(info['id']+'.pdf')
    if path.is_file():
        data=path.read_bytes()
    else:
        if not remote:raise FileNotFoundError(info['id'])
        url=info['url']
        if not allow(url) or info['size']>maxsize:raise ValueError('unverified source')
        req=urllib.request.Request(url,headers={'Accept':'application/pdf','User-Agent':'CVImage/1.0 (paper caption verification)'})
        with opener.open(req,timeout=40) as result:
            if result.status!=200 or int(result.getheader('Content-Length') or info['size'])!=info['size']:raise ValueError('changed length')
            stream=io.BytesIO()
            begin=time.monotonic()
            while stream.tell()<=info['size']:
                b=result.read(min(262144,info['size']-stream.tell()+1))
                if not b:break
                stream.write(b)
                time.sleep(max(0,begin+stream.tell()/(600*1024)-time.monotonic()))
            data=stream.getvalue()
    if len(data)!=info['size'] or hashlib.sha256(data).hexdigest()!=info['sha256']:raise ValueError('changed digest')
    return data

def complete(d,raw):
    updates={}
    with fitz.open(stream=raw,filetype='pdf') as doc:
        pages={}
        for f in d['figures']:
            page=f['page']
            if page not in pages:pages[page]=captions(lines_for(doc[page-1]))
            matches=[c['cap'] for c in pages[page] if c['num']==f['num']]
            if len(matches)!=1:continue
            cap=matches[0]
            old=f['cap']
            if len(cap)<=len(old)+3 or len(cap)>=1800:continue
            if not cap.startswith(old.rstrip('-')):continue
            if uncertain.search(cap[len(old):]) or not re.search(r'[.!?。][\)\]”"]?$',cap):continue
            updates[f['id']]=dict(page=page,number=f['num'],previous=key(old),cap=cap)
    return updates

def queue(args):
    seen={(r['id'],r['sha256']) for r in rows(journal) if r.get('event')=='checked'}
    with gzip.open(ROOT/'catalog/library.json.gz','rt',encoding='utf8') as f:docs=json.load(f)['papers']
    wanted=[]
    for d in docs:
        if d.get('subset') or not d.get('digest') or args.ids and d['id'] not in args.ids:continue
        if args.venues and d['venue'] not in args.venues:continue
        if (d['id'],d['digest']) in seen:continue
        local=(CACHE/'pdf'/(d['id']+'.pdf')).is_file()
        if not args.remote and not local:continue
        proof=read(CACHE/'proof'/(d['id']+'.json'))
        if proof['sha256']!=d['digest']:continue
        host=urlsplit(proof['url']).netloc
        if not local and host not in args.remote:continue
        score=sum(4 if short.search(g['cap']) else int(bool(re.search(r'[a-zA-Z0-9]$',g['cap']))) for g in d['figures'])
        if not args.ids and score<args.minimum:continue
        wanted.append((not local,proof['size']/(max(1,score)**.77),d['id'],proof))
    total=0
    result=[]
    for remote,_,pid,proof in sorted(wanted):
        if remote and total+proof['size']>args.mib*2**20:continue
        if remote:total+=proof['size']
        result.append((remote,pid,proof))
        if len(result)>=args.limit:break
    print(len(result),'of',len(wanted),round(total/2**20,1),'MiB',flush=True)
    return result

def run(a):
    jobs=queue(a)
    if a.plan:return
    done=collections.Counter()
    wait=0
    failures=0
    for remote,pid,proof in jobs:
        if any((LOG/(name+'.stop')).exists()for name in ('all','continuations')):break
        d=read(DATA/'records'/(pid+'.json'))
        if d.get('digest')!=proof['sha256'] or d.get('subset'):continue
        if remote:
            time.sleep(max(0,wait-time.monotonic()))
            wait=time.monotonic()+5
        result=dict(id=pid,sha256=proof['sha256'],time=int(time.time()),remote=remote)
        try:
            updates=complete(d,source(proof,remote))
            if updates:save(saved/(pid+'.json'),dict(digest=d['digest'],figures=updates))
            result.update(event='checked',updated=len(updates))
            done['updated']+=len(updates)
            failures=0
        except (OSError,ValueError,RuntimeError) as e:
            failures+=1
            result.update(event='failure',error=str(e)[:128])
            if isinstance(e,urllib.error.HTTPError) and e.code in (401,403,429,451):failures=3
        with journal.open('a',encoding='utf8') as fh:fh.write(pack(result)+'\n')
        done[result['event']]+=1
        if failures>=3:break
        if done['checked']%15==0:print(done,flush=True)
    print(done,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--remote',nargs='+',default=[])
    parser.add_argument('--venues',nargs='+')
    parser.add_argument('--ids',nargs='+')
    parser.add_argument('--limit',type=int,default=32)
    parser.add_argument('--minimum',type=int,default=4)
    parser.add_argument('--mib',type=int,default=128)
    parser.add_argument('--plan',action='store_true')
    run(parser.parse_args())
