import datetime
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from xml.etree import ElementTree

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from ingest import BASE, lines, clean, digest

ATOM='{http://www.w3.org/2005/Atom}'
ARXIV='{http://arxiv.org/schemas/atom}'
VERIFIED={'2606.24068','2609.39227'}

def records(data):
    root=ElementTree.fromstring(data)
    for item in root.iter(ATOM+'entry'):
        text=lambda key:clean(item.findtext(ATOM+key))
        match=re.fullmatch(r'https?://arxiv.org/abs/(\d{4}\.\d{5})v(\d+)',text('id'))
        if not match:
            continue
        yield dict(arxiv=match[1],version=int(match[2]),title=text('title'),authors=[clean(a.findtext(ATOM+'name'))for a in item.findall(ATOM+'author')],published=text('published'),updated=text('updated'),abstract=text('summary'),comment=clean(item.findtext(ARXIV+'comment')),ref=clean(item.findtext(ARXIV+'journal_ref')),categories=[i.get('term')for i in item.findall(ATOM+'category')])

def available():
    for path in sorted(HERE.glob('official-*.xml.gz')):
        with gzip.open(path,'rb')as stream:
            yield from records(stream.read())

def fetch():
    ids={p['arxiv'] for p in lines(BASE/'candidates.jsonl')if p['year']==2027}
    todo=sorted(ids-VERIFIED)
    if len(ids)!=568 or not all(re.fullmatch(r'26\d\d\.\d{5}',key)for key in ids):
        raise ValueError('Unexpected index')
    last=0
    for i in range(0,len(todo),142):
        path=HERE/('official-%03d.xml.gz'%i)
        if path.exists():
            continue
        queries=todo[i:i+142]
        url='https://export.arxiv.org/api/query?id_list='+','.join(queries)+'&max_results='+str(len(queries))
        time.sleep(max(0,60-(time.monotonic()-last)))
        args=['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--compressed','--proto','=https','--fail','--limit-rate','140K','--connect-timeout','15','--max-time','90','--max-filesize','1800000','-A','CVImage/1.0 (scholarly metadata; submission and revision dates)','-w','%{stderr}%{http_code}',url]
        result=subprocess.run(args,capture_output=True)
        last=time.monotonic()
        info=dict(endpoint='https://export.arxiv.org/api/query',ids=queries,status=result.stderr.decode('utf8',errors='replace')[:140],retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat(),count=0)
        if result.returncode==0 and result.stderr.strip()==b'200':
            try:
                data=list(records(result.stdout))
            except ElementTree.ParseError:
                data=[]
            if data and {p['arxiv']for p in data}<=set(queries):
                temp=path.with_suffix('.part')
                with gzip.open(temp,'wb')as out:
                    out.write(result.stdout)
                temp.replace(path)
                info.update(count=len(data),sha256=digest(path))
        with (HERE/'receipts.jsonl').open('a',encoding='utf8')as stream:
            stream.write(json.dumps(info,separators=(',',':'))+'\n')
        print(i,info['status'],info['count'],flush=True)
        if not info['count']:
            return

if __name__=='__main__':
    if '--dates' in sys.argv:
        fetch()
    print('Official dates',sum(1 for p in available()))
