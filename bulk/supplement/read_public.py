import json
import os
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
UA = 'CVImage/1.0 (academic figure metadata audit)'
SOURCES = {'huggingface.co', 'api.github.com', 'raw.githubusercontent.com', 'datasets-server.huggingface.co'}
STOP = ROOT/'pause'
MAX_DISK = 175_000_000
BASE = 'https://raw.githubusercontent.com/qwdwqfwq/topconf-paper-figure-gallery/1b8e1525b7ae54dcff4231241d862c34c7834b44/'
PB = 'https://huggingface.co/datasets/dwzhu/PaperBananaBench/resolve/2ac62aa3e9118d0ea8d169d00a8c3b0f05b9cb09/'
AN = 'https://huggingface.co/datasets/ghzlmc/DiagramBank-Anon/resolve/f2219ed0945c53f7fd4ebfd3ba6797e8d7d1a190/'
LATEST = 0.0

def grab(key,url,limit=1500000,start=0,end=None):
    global LATEST
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.netloc not in SOURCES or not re.fullmatch('[A-Za-z0-9_.-]+',key) or not key[0].isalnum():
        raise ValueError('unsupported metadata path')
    f = ROOT/key
    if f.is_file():
        body = f.read_bytes()
        if end is not None and len(body)!=end-start:
            raise ValueError('cached range size mismatch')
        return body
    if STOP.exists():
        raise RuntimeError('paused')
    if end is not None:
        limit = end - start
        if not 0<limit<=5000000:
            raise ValueError('range budget')
    used=sum(x.stat().st_size for x in ROOT.rglob('*') if x.is_file())
    if used+limit>MAX_DISK:
        raise OSError('disk budget')
    time.sleep(max(0,LATEST+4.5-time.monotonic()))
    cmd=['curl.exe' if os.name=='nt' else 'curl','--disable','--proto','=https','--proto-redir','=https','-sSfL','--limit-rate','52k','-A',UA,'--max-time',str(int(limit/32000)+65),'--connect-timeout','15','--max-filesize',str(limit),'-w','%{stderr}%{http_code}']
    if end is not None:
        cmd.extend(['--range',f'{start}-{end-1}'])
    else:
        cmd.append('--compressed')
    result=subprocess.run(cmd+[url],capture_output=True)
    LATEST=time.monotonic()
    code=result.stderr[-3:]
    body=result.stdout
    if result.returncode or len(body)>limit or (end is not None and (code!=b'206' or len(body)!=limit)) or (end is None and code!=b'200'):
        raise RuntimeError(key,result.returncode,code,len(body))
    f.write_bytes(body)
    print(key,len(body),flush=True)
    return body
