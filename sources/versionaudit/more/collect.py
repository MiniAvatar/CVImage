import csv,datetime,gzip,json,re,sys,os,subprocess,time
from pathlib import Path
M=Path(__file__).resolve().parent
sys.path.insert(0,str(M.parent))
from probe import V,D,R,P,I,N,J,BASE,local,lines,arx,records,snapshots,digest

def readcsv(path):
    with path.open(encoding='utf8')as f:return list(csv.DictReader(f,delimiter='\t'))

OLD=readcsv(V/'audit.tsv')
known={r['id']for r in OLD+readcsv(V/'late.tsv')}
processed={r['id']for r in readcsv(V/'changes.tsv')}

def sample():
    path=M/'sample.jsonl'
    if path.exists():return list(lines(path))
    ids=[p['id']for p in J[320:1250]]
    if len(set(ids))!=930 or any(I[k]!=i for i,k in enumerate(ids,321)):raise ValueError('Queue changed')
    active={f.stem for f in R.glob('*.json')}
    plus=sorted(k for k in active if k not in known and k not in ids and k in P and P[k].get('track')=='Journal')
    flags={r['id']:r['near']for r in OLD if r.get('near')}
    rows=[]
    for i,k in enumerate(ids+plus,321):
        p=P[k]if k in P else J[i-1]
        rec=local(k)
        url=rec.get('pdf')or p['pdf']
        aid,pin=arx(url)
        rows.append(dict(id=k,case=i,queue=I.get(k,''),in_records=bool(rec),prev=k in known,retired=k not in P,skip=k in processed or k not in P,near=flags.get(k,''),venue=p['venue'],year=p['year'],title=p['title'],authors=p['authors'],source=p['source'],doi=p.get('doi',''),pages=p.get('pages',''),journal=p.get('track')=='Journal',arxiv=p.get('arxiv',''),pdf=url,aid=aid,pin=pin))
    with path.open('w',encoding='utf8')as f:
        for z in rows:f.write(json.dumps(z,ensure_ascii=False)+'\n')
    return rows

def cache():
    all_data=snapshots()
    for path in [BASE/'scope'/'supplement.xml.gz',*sorted(M.glob('*.xml.gz'))]:
        if not path.is_file():continue
        with gzip.open(path,'rb')as f:
            for x in records(f.read()):
                key=x['arxiv']+('v'+str(x['version'])if path.name.startswith('archive-')else'')
                all_data[key]=x
    return all_data

def fetch(keys,label):
    log=M/'requests.jsonl'
    for n in range(0,len(keys),160):
        if sum(p.stat().st_size for p in M.rglob('*')if p.is_file())>12000000:raise ValueError('Stop at local size limit')
        chunk=keys[n:n+160]
        if not all(re.fullmatch(r'\d{4}\.\d{4,5}(?:v\d+)?',k)for k in chunk):raise ValueError('Unexpected identifier')
        url='https://export.arxiv.org/api/query?id_list='+','.join(chunk)+'&max_results='+str(len(chunk))
        if log.exists():time.sleep(max(0,65-(time.time()-log.stat().st_mtime)))
        result=subprocess.run(['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--proto','=https','--compressed','--fail','--connect-timeout','20','--max-time','75','--limit-rate','100K','--max-filesize','1250000','-A','CVImage/1.0 (public scholarly metadata; revision and venue review)',url],capture_output=True)
        info=dict(when=datetime.datetime.now(datetime.timezone.utc).isoformat(),tag=label,ids=chunk,status=result.returncode,count=0)
        if not result.returncode:
            parsed=list(records(result.stdout))
            if not parsed or len(parsed)>len(chunk):raise ValueError('Malformed or excessive response')
            path=M/(label+'-%02d.xml.gz'%len(list(M.glob(label+'-*.xml.gz'))))
            with gzip.open(path,'wb')as z:z.write(result.stdout)
            info.update(file=path.name,sha256=digest(path),count=len(parsed))
        else:
            info['error']=result.stderr.decode('utf8',errors='replace')[:160]
        with log.open('a',encoding='utf8')as f:f.write(json.dumps(info,separators=(',',':'))+'\n')
        print(label,len(chunk),info['count'],info.get('error',''),flush=True)
        if result.returncode:raise SystemExit(result.returncode)

def main():
    rows=sample()
    data=cache()
    keys=sorted({q['aid']for q in rows if q['aid']and not q['skip']})
    todo=sorted(set(keys)-data.keys())
    print('entries, source IDs, missing IDs, skipped',len(rows),len(keys),len(todo),sum(q['skip']for q in rows),flush=True)
    if '--fetch'in sys.argv:fetch(todo,'current')
    data=cache()
    archive=sorted({q['aid']+'v'+str(q['pin'])for q in rows if q['aid']in data and q['pin']and q['pin']!=data[q['aid']]['version']and not q['skip']})
    if '--fetch'in sys.argv:fetch(sorted(set(archive)-data.keys()),'archive')
    data=cache()
    print('missing',len(set(keys)-data.keys()),'historical',len(archive),'missing historical',len(set(archive)-data.keys()))

if __name__=='__main__':main()
