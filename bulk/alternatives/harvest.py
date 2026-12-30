import collections,html,io,re,time,json,csv,sys,http.client,hashlib,os
from urllib.parse import urlsplit,unquote
from pathlib import Path
from intake import ROOT,DATA,SAMPLE,MEDIA,PAGES,M,BYTE_RATE,AGENT,log,digest,queue,blocked,freecheck,verify_url,wait,Stopped,save_bytes,storefile,pagepath,page
from ijcv import index,describe,require

sources={r['id']:r for r in queue}
warning=re.compile(r'\b(adapted|reproduced|reprinted|borrowed|extracted from|taken from|modified from|derived from|permission|photo by|photographer|creative commons|rights reserved|courtesy|copyright|credits?|license[d]?|licence[d]?)\b|©|https?://|\bsources?\s*:',re.I)
def load_ledger():
    if not (ROOT/'requests.jsonl').is_file():return {}
    rows=(json.loads(x) for x in (ROOT/'requests.jsonl').read_text(encoding='utf8').splitlines()if x.strip())
    return {r['url']:r for r in rows if r.get('status')==200}
def proof(r,ledger,omitted):
    raw=page(r)
    if r['id']!=SAMPLE:require(ledger[r['article']]['sha256']==digest(raw),'article SHA mismatch')
    text=raw.decode('utf8')
    if 'retrospective open access cancellation'in text.lower():raise ValueError('OA withdrawn by publisher')
    require('rel="license"'in text and re.search(r'<a href="https?://creativecommons.org/licenses/by/4.0/" rel="license">',text),'missing publisher CC BY 4.0 statement')
    require('creative commons attribution 4.0 international license' in text.lower(),'license statement')
    rows=index(r,raw,omitted)
    for a in rows:
        require(str(a['volume'])==str(r['year']-1892),'volume mismatch')
        num=a['number']
        verify_url(a['image_url'])
        require(int(a['image_url'].split('/MediaObjects/11263_')[1].split('_')[1])==int(r['doi'].split('-')[2]),'article number mismatch')
        a.update(pid=a['id'],file=filename(a).relative_to(ROOT).as_posix(),attribution=a['authors']+', '+a['title']+', IJCV '+str(a['volume'])+' ('+str(a['year'])+'), Fig. '+num+', '+a['source']+', CC BY 4.0',license='https://creativecommons.org/licenses/by/4.0/',caption_locator='figure-'+num+'-desc',article_file=pagepath(r).relative_to(ROOT).as_posix())
        a['credit_warning']=a['credit_warning'] or bool(warning.search(a['caption']))
    return rows
def filename(row):
    ext=Path(urlsplit(row['image_url']).path).suffix.lower()
    name=row['id']+'-'+row['number']+ext
    return ROOT/name if row['id']==SAMPLE and row['number']=='2'else ROOT/'figures'/name
def assess_article():
    validated=[]
    rejected=[]
    missing=[]
    omitted=[]
    ledger=load_ledger()
    for r in queue:
        why=blocked(r)
        if why:rejected.append(dict(pid=r['id'],reason='conflict '+why));continue
        if not pagepath(r).exists():missing.append(r);continue
        try:
            tmp=[]
            validated.extend(proof(r,ledger,tmp))
            omitted.extend(tmp)
        except Exception as e:rejected.append(dict(pid=r['id'],article=r['article'],reason=type(e).__name__+' '+str(e)[:160]))
    return validated,rejected,missing,omitted
def priority(r):
    n=int(r['number'])
    s=r['caption'].lower()
    return (0 if re.search(r'\b(pipeline|overview|proposed framework|architecture|workflow|schematic|framework of)\b',s) else 1 if n in (1,2,3)else 2,n)
def ordered(rows):
    grouped=collections.defaultdict(list)
    for r in rows:grouped[r['id']].append(r)
    return [item[-1] for item in sorted((i,priority(r),pid,r)for pid,rs in grouped.items()for i,r in enumerate(sorted(rs,key=priority)))]
def rules():
    f=ROOT/'decisions.tsv'
    if not f.exists():return {}
    return {r['key']:r for r in csv.DictReader(f.open(encoding='utf-8-sig'),delimiter='\t')}
def compose():
    ledger=load_ledger()
    manual=rules()
    indexed,rejected,missing,omitted=assess_article()
    verified=[]
    todo=[]
    seen=set()
    for r in ordered(indexed):
        key=r['pid']+'-'+r['number']
        exclusion=manual.get(key,{})
        reason=''
        if exclusion.get('action')=='reject':reason=exclusion['reason']
        elif r['credit_warning']and exclusion.get('action')!='keep':reason='credit line review'
        elif not filename(r).exists():todo.append(r);continue
        else:
            try:
                raw=filename(r).read_bytes()
                expected=ledger[r['image_url']]['sha256']if r['pid']!=SAMPLE or r['number']!='2'else '3aa97434a8b3b818aec2bd1981afd9fc2006bef96564ecc92c6e4ece6d1c56d0'
                require(digest(raw)==expected,'file hash mismatch')
                q=describe(r,raw)
                require(q['sha256'] not in seen,'repeated PNG/JPEG')
                seen.add(q['sha256'])
                require(min(q['width'],q['height'])>=96 and max(q['width'],q['height'])>=500,'insufficient size')
                q['review']=exclusion.get('reason','publisher caption and image verified')
                verified.append(q)
            except Exception as e:reason=type(e).__name__+' '+str(e)[:120]
        if reason:omitted.append(dict(r,reason=reason))
    storefile('all-index.jsonl',indexed)
    storefile('missing-pages.jsonl',missing)
    storefile('rejected-papers.jsonl',rejected)
    storefile('rejected-images.jsonl',omitted)
    storefile('pending.jsonl',todo)
    storefile('ready.jsonl',verified)
    print('papers',len(queue),'missing',len(missing),'rejected',len(rejected),'indexed figures',len(indexed),'held figures',len(omitted),'pending',len(todo),'ready',len(verified),'papers with images',len({x['pid']for x in verified}),flush=True)
    covered={x['pid'] for x in verified}
    failed=collections.Counter((x['pid'],x['number'])for x in map(json.loads,(ROOT/'requests.jsonl').read_text(encoding='utf8').splitlines())if x['status']=='image-error')
    attempts=lambda x:failed[(x['pid'],x['number'])]
    return sorted((x for x in todo if attempts(x)<2),key=lambda x:(x['pid']in covered,attempts(x)))
def grab(rows):
    client=None
    streak=0
    try:
        for i,r in enumerate(rows):
            if blocked(r)or filename(r).exists():continue
            u=r['image_url']
            require(verify_url(u)==MEDIA,'host')
            freecheck(5*M)
            wait(MEDIA)
            if client is None:client=http.client.HTTPSConnection(MEDIA,timeout=35)
            try:
                client.request('GET',urlsplit(u).path,headers={'User-Agent':AGENT,'Accept':'image/png,image/jpeg','Accept-Encoding':'identity'})
                resp=client.getresponse()
                if resp.status in (403,429):
                    save_bytes(ROOT/('pause-'+MEDIA),str(resp.status).encode())
                    log(resp.status,pid=r['pid'],number=r['number'],url=u)
                    raise Stopped('media HTTP '+str(resp.status))
                require(resp.status==200,'HTTP '+str(resp.status))
                mime=resp.headers.get_content_type()
                require(mime in ('image/png','image/jpeg'),'mime')
                length=int(resp.getheader('Content-Length','0'))
                require(length<=5*M,'size cap')
                b=bytearray()
                t=time.monotonic()
                while True:
                    c=resp.read(32768)
                    if not c:break
                    b.extend(c)
                    require(len(b)<=5*M,'limit')
                    due=len(b)/BYTE_RATE-(time.monotonic()-t)
                    if due>0:time.sleep(due)
                raw=bytes(b)
                require(not length or len(raw)==length,'length mismatch')
                rec=describe(r,raw)
                require((mime=='image/png')==u.endswith('.png'),'type')
                freecheck(len(b))
                log(200,pid=r['pid'],number=r['number'],url=u,size=len(raw),sha256=rec['sha256'],width=rec['width'],height=rec['height'],mime=mime)
                save_bytes(filename(r),raw)
                streak=0
                if i%12==0:print('media',i+1,len(rows),r['pid'],r['number'],len(b),flush=True)
                if i+1 in (36,110,210,300):compose()
            except Stopped:raise
            except Exception as e:
                client.close()
                client=None
                streak+=1
                log('image-error',pid=r['pid'],number=r['number'],url=u,reason=type(e).__name__+': '+str(e)[:105])
                print(r['pid'],r['number'],type(e).__name__,str(e)[:100],flush=True)
                if streak>=3:raise Stopped('consecutive media errors')
                time.sleep(15)
    finally:
        if client:client.close()
if __name__=='__main__':
    todo=compose()
    if '--download'in sys.argv:
        try:grab(todo)
        except Stopped as e:print('Paused',e)
        finally:compose()
