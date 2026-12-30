import csv
from pathlib import Path
import gzip
import json
import os
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'early'))
from metadata import BASE, lines, records
D=BASE.parent/'data'
P={p['id']:p for p in lines(D/'candidates.jsonl')}
A={i:P[row[1]] for i,row in enumerate(csv.reader((HERE/'preselect.tsv').open(encoding='utf8'),delimiter='\t'),1)}
IDS=[3,5,8,21,59,70,92,118,133,143,177,187,193,195,199,213,241,280,284]
keys={A[k]['arxiv']:k for k in IDS if A[k].get('arxiv')}
cache=HERE/'supplement.xml.gz'

def fetch():
    if cache.exists():
        return
    url='https://export.arxiv.org/api/query?id_list='+','.join(sorted(keys))+'&max_results='+str(len(keys))
    result=subprocess.run(['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--proto','=https','--fail','--compressed','--limit-rate','75K','--max-filesize','180000','--max-time','40','--connect-timeout','10','-A','CVImage/1.0 (scholarly metadata; targeted relevance review)',url],capture_output=True)
    if result.returncode:
        print(result.stderr.decode('utf8',errors='replace')[:300])
        raise SystemExit(result.returncode)
    if set(r['arxiv']for r in records(result.stdout))!=set(keys):
        raise ValueError('Partial response')
    with gzip.open(cache,'wb')as z:
        z.write(result.stdout)

def recent():
    if not cache.exists():
        return {}
    with gzip.open(cache,'rb')as z:
        return {keys[p['arxiv']]:p for p in records(z.read())}

if __name__=='__main__':
    if '--fetch'in sys.argv:
        fetch()
    print(len(keys),len(recent()))
    for i,p in sorted(recent().items()):
        print(i,p['title'][:42],p['abstract'][-176:])
