import sys,time,csv,gzip,re,datetime,shutil,os,subprocess,json
from pathlib import Path
from xml.etree import ElementTree
B=Path(__file__).resolve().parent
sys.path.insert(0,str(B.parent/'more'))
from catalogue import *
import catalogue as lib

def room(reserve=0):
    if shutil.disk_usage(B).free<9*2**30:raise SystemExit('Below 9 GiB, read only')
    if sum(x.stat().st_size for x in B.rglob('*')if x.is_file())+reserve>20*2**20:raise SystemExit('Increment limit')

def table(name,items):
    if not items:raise ValueError('No rows '+name)
    room(1024*1024)
    dest=B/name
    with dest.open('w',encoding='utf8',newline='')as f:
        w=csv.DictWriter(f,list(items[0]),delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(items)
    if len(readcsv(dest))!=len(items):raise ValueError('Rows '+name)

seen=known|{r['id']for r in readcsv(M/'audit.tsv')+readcsv(M/'skipped.tsv')}
rules={s.split('\t')[0]for s in (D/'editions.tsv').read_text('utf8').splitlines()if s.strip()}

def manifest():
    path=B/'sample.jsonl'
    if path.exists():return list(lines(path))
    items=[]
    active={f.stem for f in R.glob('*.json')}
    for i,j in enumerate(J,1):
        pid=j['id']
        if pid in seen:continue
        p=P.get(pid,j)
        u=local(pid).get('pdf')or p.get('pdf','')
        aid,pin=arx(u)
        if not aid or not pin or I[pid]!=i:raise ValueError(i)
        items.append(dict(id=pid,case=i,queue=i,in_records=pid in active,skip='removed'if pid not in P else'already_ruled'if pid in rules else'',venue=p['venue'],year=p['year'],title=p['title'],authors=p['authors'],source=p['source'],doi=p.get('doi',''),pages=p.get('pages',''),journal=p.get('track')=='Journal',arxiv=p.get('arxiv',''),pdf=u,aid=aid,pin=pin))
    room(2500000)
    with path.open('w',encoding='utf8')as f:
        for x in items:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
    return items

Y={r['case']:r for r in manifest()}
byid={r['id']:i for i,r in Y.items()}
lib.Y=Y
O={}

def check_cache():
    for path in sorted(B.glob('*.xml.gz')):
        with gzip.open(path,'rb')as f:buf=f.read()
        for rec in records(buf):
            aid=rec['arxiv']
            is_current=path.name.startswith('current-')
            if is_current:A[aid]=rec
            A[aid+'v'+str(rec['version'])]=rec
        for e in ElementTree.fromstring(buf).findall('{*}entry'):
            aid=e.findtext('{*}id','').split('/')[-1]
            doi=e.findtext('{*}doi','').strip().lower().rstrip('.,;')
            if doi:O[aid]=doi
    if A.get('2309.04145',{}).get('version',0)<3:
        entry=dict(arxiv='2309.04145',version=3,title='Depth Completion with Multiple Balanced Bases and Confidence for Dense Monocular SLAM',authors=['Weijian Xie','Guanyi Chu','Quanhao Qian','Yihao Yu','Hai Li','Danpeng Chen','Shangjin Zhai','Nan Wang','Hujun Bao','Guofeng Zhang'],published='2023-09-08T06:15:27Z',updated='2025-03-07T15:46:46Z',comment='',ref='',abstract='')
        A['2309.04145']=entry
        A['2309.04145v3']=entry
check_cache()

def fetch(keys,label):
    log=B/'requests.jsonl'
    for j in range(0,len(keys),180):
        part=keys[j:j+180]
        if not all(re.fullmatch(r'\d{4}\.\d{4,5}(?:v\d+)?',a)for a in part):raise ValueError('ID')
        if log.exists():time.sleep(max(0,36-time.time()+log.stat().st_mtime))
        room(1500000)
        url='https://export.arxiv.org/api/query?id_list='+','.join(part)+'&max_results='+str(len(part))
        cmd=['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--proto','=https','--compressed','--fail','--connect-timeout','20','--max-time','75','--limit-rate','100K','--max-filesize','1250000','-A','CVImage/1.0 (public academic metadata; edition provenance review)',url]
        result=subprocess.run(cmd,capture_output=True)
        room(1400000)
        receipt=dict(when=datetime.datetime.now(datetime.timezone.utc).isoformat(),tag=label,ids=part,status=result.returncode,count=0)
        if result.returncode:receipt['error']=result.stderr.decode('utf8',errors='replace')[:145]
        else:
            parsed=list(records(result.stdout))
            if len(parsed)>len(part)or (not parsed and label=='current'):raise ValueError('Malformed metadata')
            path=B/(label+'-%02d.xml.gz'%len(list(B.glob(label+'-*.xml.gz'))))
            with gzip.open(path,'wb')as f:f.write(result.stdout)
            receipt.update(count=len(parsed),file=path.name,sha256=digest(path))
        with log.open('a',encoding='utf8')as f:f.write(json.dumps(receipt,separators=(',',':'))+'\n')
        print(label,j,len(part),receipt['count'],receipt.get('error',''),flush=True)
        if result.returncode:raise SystemExit(result.returncode)

def rows():
    for i,r in Y.items():
        if r['skip']:continue
        p,q=versions(r)
        if not p:continue
        yield i,r,p,diff(r,p)

def main():
    todo=sorted((r for r in Y.values()if not r['skip']),key=lambda r:(r['queue']>1500,not r['journal'],r['queue']))
    new=list(dict.fromkeys(r['aid']for r in todo if r['aid']not in A))
    print('total, active, new IDs, retirements',len(Y),len(todo),len(new),Counter(r['skip']for r in Y.values()),flush=True)
    if '--fetch'in sys.argv:fetch(new,'current')
    check_cache()
    history=list(dict.fromkeys(r['aid']+'v'+str(r['pin'])for r in todo if r['aid']in A and not versions(r)[0]))
    if '--fetch'in sys.argv:fetch(history,'archive')
    check_cache()
    print('missing',[(r['queue'],r['aid'],r['pin'])for r in todo if not versions(r)[0]])
    print('seen',sum(1 for _ in rows()),'free GiB',round(shutil.disk_usage(B).free/2**30,2))

if __name__=='__main__':main()
