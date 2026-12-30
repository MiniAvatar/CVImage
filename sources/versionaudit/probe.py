from pathlib import Path
import sys,re,csv,json,gzip,os,subprocess,datetime,time
from collections import Counter
V=Path(__file__).resolve().parent
sys.path.insert(0,str(V.parent/'early'))
from metadata import BASE,lines,records,digest
D=BASE.parent/'data'
R=D/'records'
P={p['id']:p for p in lines(D/'candidates.jsonl')}
byurl={p['source']:pid for pid,p in P.items()}
J=list(lines(D/'b-journals.jsonl'))
I={p['id']:i for i,p in enumerate(J,1)}
N=list(lines(D/'near.jsonl'))
ARXIV=re.compile(r'/(\d{4}\.\d{4,5})(?:v(\d+))?(?:\.pdf)?(?:\?.*)?$')
def local(pid):
    f=R/(pid+'.json')
    return json.loads(f.read_text('utf8'))if f.is_file()else {}

def arx(url):
    m=ARXIV.search(url)
    if m:return m[1],int(m[2]or'0')
    return '',0

def plan():
    ids=set()
    near={}
    for i,r in enumerate(N,1):
        for col in ('source_a','source_b'):
            pid=byurl.get(r[col])
            if pid:
                ids.add(pid)
                near.setdefault(pid,[]).append(i)
    ids.update(p['id']for p in J[:320])
    existing={f.stem for f in R.glob('*.json')}
    ids.update(pid for pid in existing if P.get(pid,{}).get('track')=='Journal' or pid in I)
    rows=[]
    for pid in sorted(ids,key=lambda k:(I.get(k,99999),k)):
        p=P[pid]
        item=local(pid)
        url=item.get('pdf')or p.get('pdf','')
        key,v=arx(url)
        k=p.get('arxiv')or''
        if not key:key=k
        rows.append(dict(id=pid,queue=I.get(pid,''),near=near.get(pid,[]),venue=p['venue'],year=p['year'],record=bool(item),pdf=url,arxiv=key,version=v,candidate_arxiv=k,doi=p.get('doi',''),title=p['title'],authors=p['authors'],source=p['source'],pages=p.get('pages',''),actual_pages=item.get('validation',{}).get('pages',0),captions=len(item.get('figures',[])),journal=p.get('track')=='Journal'))
    path=V/'input.jsonl'
    if path.exists():
        return list(lines(path))
    with path.open('w',encoding='utf8')as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    return rows

def snapshots():
    out={}
    for f in sorted(V.glob('*.xml.gz')):
        with gzip.open(f,'rb')as z:
            for p in records(z.read()):
                key=p['arxiv']if f.name.startswith('current')else p['arxiv']+'v'+str(p['version'])
                out[key]=p
    return out

def request(keys,tag):
    if not keys:return
    for n in range(0,len(keys),142):
        ids=keys[n:n+142]
        if not all(re.fullmatch(r'\d{4}\.\d{4,5}(?:v\d+)?',k)for k in ids):
            raise ValueError('Unexpected identifier')
        url='https://export.arxiv.org/api/query?id_list='+','.join(ids)+'&max_results='+str(len(ids))
        f=V/(tag+'-%04d.xml.gz'%(sum(1 for x in V.glob(tag+'-*.xml.gz'))))
        log=V/'receipts.jsonl'
        if log.exists():
            wait=max(0,63-(time.time()-log.stat().st_mtime))
            if wait:time.sleep(wait)
        res=subprocess.run(['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--proto','=https','--compressed','--fail','--connect-timeout','15','--max-time','90','--limit-rate','100K','--max-filesize','1200000','-A','CVImage/1.0 (scholarly metadata; paper version review)',url],capture_output=True)
        row=dict(retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat(),ids=ids,tag=tag,count=0,status=res.returncode)
        if res.returncode:
            row['error']=res.stderr.decode('utf8',errors='replace')[:240]
        else:
            parsed=list(records(res.stdout))
            if not parsed or len(parsed)>len(ids):
                raise ValueError('Unexpected response')
            with gzip.open(f,'wb')as z:z.write(res.stdout)
            row.update(count=len(parsed),name=f.name,sha256=digest(f))
        with log.open('a',encoding='utf8')as z:
            z.write(json.dumps(row,separators=(',',':'))+'\n')
        print(tag,n,len(ids),row['count'],row.get('error',''),flush=True)
        if res.returncode:raise SystemExit(res.returncode)

def run():
    rows=plan()
    keys=sorted({r['arxiv']for r in rows if r['arxiv']})
    print(len(rows),len(keys),sum(r['journal']for r in rows),sum(r['record']for r in rows),flush=True)
    data=snapshots()
    todo=[k for k in keys if k not in data]
    if '--fetch'in sys.argv:
        request(todo,'current')
    data=snapshots()
    prior=sorted({r['arxiv']+'v'+str(r['version'])for r in rows if r['arxiv']in data and r['version']and data[r['arxiv']]['version']!=r['version']})
    if '--fetch'in sys.argv:
        request([k for k in prior if k not in data],'archive')
    data=snapshots()
    print('left',len(set(keys)-data.keys()),len(set(prior)-data.keys()))
if __name__=='__main__':
    run()
