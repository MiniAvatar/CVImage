import datetime
import gzip
import json
import os
import re
import subprocess
import time

from metadata import BASE, HERE, VERIFIED, available, digest, lines, records

def archived():
    saved=HERE/'archive-input.jsonl'
    if saved.exists():
        return list(lines(saved))
    return [dict(id=p['id'],arxiv=p['arxiv'],title=p['title'],pdf=p['pdf'],venue=p['venue'],year=p['year'])for p in lines(BASE.parent/'cache/recon/candidates.jsonl') if p.get('year')==2027]

def pins():
    lookup={p['arxiv']:p['version']for p in available()}
    ids=[]
    for p in archived():
        match=re.search(r'/(\d{4}\.\d{5})v(\d+)\.pdf$',p['pdf'])
        if not match or match[1]!=p['arxiv'] or match[1] in VERIFIED:
            continue
        if int(match[2])<lookup.get(match[1],0):
            ids.append(match[1]+'v'+match[2])
    return sorted(set(ids))

def collect():
    target=HERE/'pinned.xml.gz'
    if target.exists():
        return
    keys=pins()
    if not 0<len(keys)<=111:
        raise ValueError('Unexpected number of prior versions')
    log=HERE/'receipts.jsonl'
    info=list(lines(log))
    if len(info)<4 or any(x['status']!='200' for x in info):
        raise RuntimeError('Earlier metadata queries incomplete')
    delay=time.time()-datetime.datetime.fromisoformat(info[-1]['retrieved']).timestamp()
    if delay<60:
        time.sleep(61-delay)
    url='https://export.arxiv.org/api/query?id_list='+','.join(keys)+'&max_results='+str(len(keys))
    args=['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--compressed','--proto','=https','--fail','--limit-rate','140K','--connect-timeout','15','--max-time','90','--max-filesize','1800000','-A','CVImage/1.0 (archived public title metadata)','-w','%{stderr}%{http_code}',url]
    res=subprocess.run(args,capture_output=True)
    if res.returncode or res.stderr.strip()!=b'200':
        print(res.returncode,res.stderr[:110])
        return
    rows=list(records(res.stdout))
    if not rows:
        return
    requested=set(keys)
    matching=[p for p in rows if p['arxiv']+'v'+str(p['version']) in requested]
    print('Exact archived versions',len(matching),'out of',len(keys))
    if matching:
        tmp=target.with_suffix('.part')
        with gzip.open(tmp,'wb')as out:
            out.write(res.stdout)
        tmp.replace(target)
        with log.open('a',encoding='utf8')as stream:
            stream.write(json.dumps(dict(endpoint='https://export.arxiv.org/api/query',ids=keys,status='200',retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat(),count=len(matching),sha256=digest(target)))+'\n')

if __name__=='__main__':
    collect()
