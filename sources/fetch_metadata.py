import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

BASE=Path(__file__).resolve().parent
CACHE=BASE/'public'
LOG=BASE/'requests.jsonl'
allowed={'arxiv.org','api.crossref.org','api2.openreview.net','api.openalex.org','aaai.org','www.vldb.org','www.ubicomp.org','2026.acmmm.org','2027.sigmodconf.hosting.acm.org','2026.sigmod.org','2025.sigmod.org','2024.sigmod.org'}
stopped=set()
last={}
allowed.update({'ieeevis.org','www.ieeevis.org','cscw.acm.org','programs.sigchi.org'})
MEETINGS={
    'atc':'https://atc.sigops.org/2026/accepted.html',
    'mobicom':'https://www.sigmobile.org/mobicom/2026/accepted.html',
    'sc':'https://sc26.supercomputing.org/proceedings/papers/index.html',
    'ccs':'https://www.sigsac.org/ccs/CCS2026/program/accepted-papers.html',
    'ase':'https://conf.researchr.org/track/ase-2026/ase-2026-research-track',
    'rtss':'https://2026.rtss.org/program/program/',
    'micro':'https://www.microarch.org/micro59/program/',
    'issta':'https://conf.researchr.org/track/issta-2026/issta-2026-research-papers',
    'oopsla':'https://2026.splashcon.org/track/splash-2026/oopsla-2026',
    'focs':'https://focs.computer.org/2026/accepted-papers/'
}
allowed.update(urlsplit(url).hostname for url in MEETINGS.values())

def fetch(name,url,limit=12000000,wait=4):
    host=urlsplit(url).hostname
    if host not in allowed or not url.startswith('https://') or not re.fullmatch(r'[\w.-]+',name):
        raise ValueError((name,url))
    path=CACHE/name
    if path.exists():
        return path
    if host in stopped:
        return None
    CACHE.mkdir(exist_ok=True)
    time.sleep(max(0,wait-(time.monotonic()-last.get(host,0))))
    part=path.with_suffix(path.suffix+'.part')
    result=subprocess.run(['curl.exe' if os.name=='nt' else 'curl','--silent','--show-error','--compressed','--proto','=https','--max-redirs','2','--connect-timeout','12','--max-time','110','--max-filesize',str(limit),'-A','CVImage/1.0 (scholarly bibliography; metadata only)','-o',str(part),'-w','%{http_code} %{content_type}',url],capture_output=True,text=True)
    last[host]=time.monotonic()
    code=result.stdout.split(' ')[0]
    valid=False
    info=result.stderr.strip()[:250]
    if result.returncode==0 and code=='200' and part.exists():
        body=part.read_bytes()
        if name.endswith('json'):
            try:
                json.loads(body)
                valid=True
            except ValueError:
                info='invalid json'
        elif name.endswith('.js') and 'javascript' in result.stdout and len(body)>200:
            valid=True
        elif name.endswith('html') and len(body)>1000 and 'text/html' in result.stdout:
            valid=not re.search(rb'(?i)(?:captcha|access denied|just a moment|checking your browser|making sure you.re not a bot|your request is being verified|403 forbidden|unusual traffic)',body[:2000])
            if not valid:
                info='challenge'
        if valid:
            os.replace(part,path)
    if code in {'401','403','429','451','000','503'} or info=='challenge':
        stopped.add(host)
    entry=dict(time=datetime.datetime.now(datetime.timezone.utc).isoformat(),url=url,name=name,status=result.stdout,valid=valid,info=info,bytes=path.stat().st_size if valid else 0)
    with LOG.open('a',encoding='utf8') as stream:
        stream.write(json.dumps(entry,ensure_ascii=False)+'\n')
    print(name,entry['status'],entry['bytes'],info[:90],flush=True)
    return path if valid else None

def crossref(year,venue,page=0,interval=4):
    names={'siggraph':f'ACM SIGGRAPH {year} Conference Papers','vr':f'{year} IEEE Conference Virtual Reality and 3D User Interfaces (VR)','vis':f'{year} IEEE Visualization Conference (VIS)','mm':f'Proceedings of the {year-1992}th ACM International Conference on Multimedia'}
    params={'query.container-title':names[venue],'filter':f'from-pub-date:{year}-01-01,until-pub-date:{year}-12-31,type:proceedings-article','rows':'350','offset':str(350*page),'select':'title,author,container-title,published,DOI,page,URL,ISBN,link'}
    return fetch(f'{venue}-{year}-{page}.json','https://api.crossref.org/works?'+urlencode(params),7000000,interval)

def listing(code,offset=0,n=1000,month=12):
    return fetch(f'arxiv-{code}-26{month:02d}-{offset}.html',f'https://arxiv.org/list/{code}/2026-{month:02d}?skip={offset}&show={n}',16000000,20.0)

def acm_titles():
    cursor='*'
    for i in range(3):
        params={'query.container-title':'Proceedings of the 34th ACM International Conference on Multimedia','filter':'from-pub-date:2026-11-09,until-pub-date:2026-11-09,prefix:10.1145,type:proceedings-article','rows':'1000','cursor':cursor,'select':'title,container-title,DOI,page,published'}
        path=fetch(f'mm-2026-vol{i}.json','https://api.crossref.org/works?'+urlencode(params),2500000,45.0)
        if not path:
            return
        msg=json.loads(path.read_text('utf8'))['message']
        cursor=msg.get('next-cursor')
        if not cursor or len(msg.get('items',[]))<1000:
            return

def in_use():
    for path in (BASE.parent/'logs').glob('*.jsonl'):
        if time.time()-path.stat().st_mtime>65:
            continue
        with path.open('rb') as stream:
            stream.seek(max(0,path.stat().st_size-12288))
            for line in stream.read().splitlines():
                if b'https://arxiv.org/' not in line:
                    continue
                try:
                    info=json.loads(line)
                except (ValueError,UnicodeDecodeError):
                    continue
                if str(info.get('url','')).startswith('https://arxiv.org/') and time.time()-float(info.get('time',time.time()))<60:
                    return True
    return False

def months():
    waits=0
    for month,code in [(12,'cs.LG')]+[(m,'cs.CV') for m in range(11,0,-1)]:
        for idx in range(0,12000,1000):
            cached=(CACHE/f'arxiv-{code}-26{month:02d}-{idx}.html').exists()
            while not cached and in_use() and waits<5 and not (BASE/'halt-arxiv').exists():
                print('Yielding to PDF transfers',flush=True)
                waits+=1
                time.sleep(120)
            if not cached and in_use() or (BASE/'halt-arxiv').exists() or 'arxiv.org' in stopped:
                print('Paused to share host',flush=True)
                return
            path=listing(code,idx,month=month)
            if not path:
                break
            text=path.read_text('utf8')
            m=re.search(r'Total of ([\d,]+) entries',text)
            total=int(m[1].replace(',','')) if m else 0
            if idx+1000>=total:
                break

def book(venue,year,isbn):
    params={'filter':f'isbn:{isbn},type:proceedings-article','rows':'500','select':'title,author,container-title,published,DOI,page,URL,ISBN,link'}
    return fetch(f'{venue}-{year}-book.json','https://api.crossref.org/works?'+urlencode(params))

def query(venue,year,title,offset=0):
    params={'query.container-title':title,'filter':f'from-pub-date:{year}-01-01,until-pub-date:{year}-12-31,type:proceedings-article','rows':'900','offset':str(offset),'select':'title,author,container-title,published,DOI,page,URL,ISBN,link'}
    return fetch(f'{venue}-{year}-q{offset}.json','https://api.crossref.org/works?'+urlencode(params))

def siggraph():
    for year,suffix in [(2024,'3641519.3657422'),(2025,'3721238.3730754')]:
        first=fetch('conference-'+str(year)+'.json','https://api.crossref.org/works/10.1145/'+suffix,750000,40)
        if not first:
            break
        volume=json.loads(first.read_text('utf8'))['message']['container-title'][0]
        print(year,volume,flush=True)
        params={'query.container-title':volume,'filter':f'from-pub-date:{year}-01-01,until-pub-date:{year}-12-31,type:proceedings-article','rows':'300','select':'title,author,container-title,published,DOI,page,URL'}
        if not fetch(f'siggraph-{year}-specific.json','https://api.crossref.org/works?'+urlencode(params),4000000,40):
            break

if __name__=='__main__':
    if 'visjson' in sys.argv:
        for year in (2024,2025):
            fetch(f'vispapers-{year}.json',f'https://ieeevis.org/year/{year}/program/papers.json',20000000,12)
    if 'mm' in sys.argv:
        for page in range(1,7):
            f=crossref(2026,'mm',page,60)
            if not f:
                break
            data=json.loads(f.read_text('utf8'))['message']['items']
            if not any(p.get('DOI','').startswith('10.1145/3767308.')for p in data):
                break
    if 'cataloglinks' in sys.argv:
        for year in (2024,2025):
            fetch(f'links-{year}.js',f'https://ieeevis.org/static/{year}/js/data/api.js',120000,12)
        fetch('cscw-program.html','https://programs.sigchi.org/cscw/2026')
    if 'vispapers' in sys.argv:
        for year in (2024,2025):
            fetch(f'vistitles-{year}.html',f'https://ieeevis.org/year/{year}/program/papers.html',16000000,20)
    if 'vis' in sys.argv:
        for year in (2024,2025):
            fetch(f'fullpapers-{year}.html',f'https://ieeevis.org/year/{year}/program/event_v-full.html',4000000,8)
        fetch('fullpapers-2026.html','https://ieeevis.org/year/2026/program/content/?type=full',6000000,8)
        fetch('cscw-2024.html','https://cscw.acm.org/2024/index.php/program/')
        fetch('cscw-2025.html','https://cscw.acm.org/2025/',3000000,8)
        fetch('cscw-2026.html','https://cscw.acm.org/2026/',3000000,8)
    if 'siggraph' in sys.argv:
        siggraph()
    if 'months' in sys.argv:
        months()
    if 'probe' in sys.argv:
        listing('cs.CV')
        crossref(2026,'siggraph')
        fetch('aaai27.json','https://api2.openreview.net/notes?content.venueid=AAAI.org/2027/Conference&limit=1')
        fetch('vldb20.html','https://www.vldb.org/pvldb/vol20.html')
        fetch('ubicomp27.html','https://www.ubicomp.org/ubicomp-iswc-2027/imwut-papers/')
    if 'meetings' in sys.argv:
        for venue,url in MEETINGS.items():
            if (CACHE/(venue+'-2026.html')).exists():
                continue
            fetch(venue+'-2026.html',url)
            time.sleep(12)
    if 'mm-volume' in sys.argv:
        acm_titles()
    if 'cscw-volume' in sys.argv:
        params={'filter':'issn:2573-0142,from-pub-date:2026-01-01,until-pub-date:2026-12-31,type:journal-article','rows':'1000','select':'title,author,volume,issue,container-title,DOI,page,published'}
        fetch('pacmhci-2026.json','https://api.crossref.org/works?'+urlencode(params),4500000)
    if 'more' in sys.argv:
        listing('cs.CV')
        fetch('vldb20.html','https://www.vldb.org/pvldb/volumes/20')
        crossref(2026,'mm')
        for v,books in {'siggraph':['9798400705250','9798400715402','9798400725548'],'vr':['9798350374025','9798331536459','9798331559458']}.items():
            for y,b in enumerate(books,2024):
                book(v,y,b)
        for y in (2024,2025,2026):
            crossref(y,'vis')
    if 'december' in sys.argv:
        fetch('vldb20.html','https://www.vldb.org/pvldb/volumes/20/')
        for code in ['cs.CV','cs.MM','cs.GR','cs.AI','cs.RO','cs.CL']:
            first=listing(code)
            if first:
                m=re.search(r'Total of ([\d,]+) entries',first.read_text('utf8'))
                total=int(m[1].replace(',','')) if m else 0
                for start in range(1000,min(10000,total),1000):
                    if not listing(code,start):
                        break
    if 'volumes' in sys.argv:
        for y in (2024,2025,2026):
            query('siggraph',y, f'ACM SIGGRAPH {y} Conference Papers' if y<2026 else 'Proceedings of the Special Interest Group on Computer Graphics and Interactive Techniques Conference')
            query('vr',y,f'{y} IEEE Conference Virtual Reality and 3D User Interfaces (VR)')
        query('vis',2026,'2026 IEEE Visualization and Visual Analytics (VIS)')
        for start in (350,1250,2150):
            query('mm',2026,'Proceedings of the 34th ACM International Conference on Multimedia',start)
