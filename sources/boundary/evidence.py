import csv
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from ingest import BASE, export, norm, read, lines
from select_cv import records

def review_set():
    with (BASE/'sync_review.csv').open(encoding='utf-8-sig')as stream:
        return [p for p in csv.DictReader(stream)if p['action']=='review']

def local():
    rows=review_set()
    titles={norm(p['title']):p['id']for p in rows}
    pmap={norm(p['title']):p for p in records()if norm(p['title'])in titles}
    old={p['id']:p for p in lines(BASE.parent/'data/candidates.jsonl')if p.get('id')in set(titles.values())}
    for n,p in enumerate(rows,1):
        raw=pmap[norm(p['title'])]
        previous=old.get(p['id'],{})
        doc={k:p[k]for k in ('title','source','id','venue','year')}
        doc.update(index=n)
        for field in ('doi','arxiv','abstract','origin'):
            doc[field]=raw.get(field) or previous.get(field) or ''
        doc.update(type='local_abstract' if doc['abstract'] else 'title',evidence_url=doc['source'])
        yield doc

def query(rows):
    needed=[r['doi'].lower()for r in rows if r['doi'] and not r['abstract'] and re.fullmatch(r'10\.\d{4,9}/[-._()/a-zA-Z0-9]+',r['doi'])]
    for start in (0,60):
        path=ROOT/f'openalex-{start}.json.gz'
        if path.exists() or start>=len(needed):
            continue
        if start>0:
            time.sleep(60)
        keys=needed[start:start+60]
        params=urlencode(dict(filter='doi:'+'|'.join(keys),per_page=len(keys),select='doi,id,title,abstract_inverted_index'))
        cmd=['curl.exe' if os.name=='nt' else 'curl','--disable','--proto','=https','--silent','--show-error','--fail','--compressed','--connect-timeout','15','--max-time','100','--max-filesize','4000000','-A','CVImage/1.0 (public academic metadata only)','https://api.openalex.org/works?'+params]
        response=subprocess.run(cmd,capture_output=True)
        if response.returncode:
            print('Request unavailable',response.returncode,response.stderr[:125])
            return
        obj=json.loads(response.stdout)
        if 'results'not in obj:
            return
        print('Results',len(obj['results']),'with abstract',sum(bool(x.get('abstract_inverted_index'))for x in obj['results']),flush=True)
        with gzip.open(path,'wb')as out:
            out.write(response.stdout)

def enrich(rows):
    pool={r['doi'].lower():r for r in rows if r.get('doi')}
    for p in ROOT.glob('openalex-*.json.gz'):
        with gzip.open(p,'rt',encoding='utf8') as stream:
            items=json.load(stream).get('results',[])
        for item in items:
            key=(item.get('doi') or '').lower().split('doi.org/')[-1]
            r=pool.get(key)
            if r is None or r['abstract'] or norm(r['title'])!=norm(item.get('title')or ''):
                continue
            words=item.get('abstract_inverted_index')or{}
            text=' '.join(w for i,w in sorted((i,w)for w,loc in words.items()for i in loc))
            if len(text)>120:
                r.update(type='indexed_abstract',abstract=text,evidence_url=item['id'])
    return rows

def main():
    path=ROOT/'local.jsonl'
    if not path.exists():
        export(path,local())
    rows=list(lines(path))
    if '--openalex' in sys.argv:
        query(rows)
    final=enrich(rows)
    export(ROOT/'evidence.jsonl',final)
    print(len(final),sum(bool(p['abstract'])for p in final))

if __name__=='__main__':
    main()
