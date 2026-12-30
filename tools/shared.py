import hashlib, html, json, re, stat, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, CACHE, LOG = (ROOT / name for name in ('data','cache','logs'))
for path in (DATA,CACHE,LOG):
    path.mkdir(exist_ok=True)

def clean(s):
    return ' '.join(html.unescape(str(s or '')).split())

def pdf_credit(url):
    if url.startswith('https://arxiv.org/pdf/'):return 'arXiv PDF'
    if url.startswith(('https://proceedings.mlr.press/','https://raw.githubusercontent.com/mlresearch/')):return 'PMLR PDF'
    if url.startswith('https://proceedings.iclr.cc/'):return 'ICLR 论文集 PDF'
    if url.startswith(('https://proceedings.neurips.cc/','https://papers.nips.cc/','https://proceedings.nips.cc/')):return 'NeurIPS 论文集 PDF'
    return '论文 PDF'

def norm(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD',clean(s)).casefold())

def key(s):
    return hashlib.sha256(s.encode('utf8')).hexdigest()[:12]

def pack(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))

def read(path):
    return json.loads(path.read_bytes())

def media_file(path,base,validated,required=True):
    parent=path.parent
    if parent not in validated:
        if not parent.is_relative_to(base) or parent.resolve()!=parent.absolute():
            raise ValueError('invalid asset folder '+str(parent))
        validated.add(parent)
    try:entry=path.lstat()
    except FileNotFoundError:
        if required:raise
        return None
    if not stat.S_ISREG(entry.st_mode) or getattr(entry,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('invalid asset file '+str(path))
    return entry

def atomic(path,b):
    path.parent.mkdir(exist_ok=True,parents=True)
    temp=path.with_suffix(path.suffix+'.part')
    temp.write_bytes(b)
    temp.replace(path)

def save(path,obj):
    atomic(path,pack(obj).encode())

def rows(path):
    if path.is_file():
        with path.open('r',encoding='utf-8-sig') as f:
            for s in f:
                if s.strip():
                    yield json.loads(s)

def dump(path,items):
    atomic(path,''.join(pack(item)+'\n' for item in items).encode())

def authors_match(left,right):
    a={norm(x) for x in left.split(',') if len(norm(x))>=4}
    b={norm(x) for x in right.split(',') if len(norm(x))>=4}
    return bool(a&b)

from topics import tasks, RULES

def standard(r):
    t=clean(r['title'])
    return dict(r,title=t,id='c'+key(norm(t)),venue=clean(r['venue']),year=int(r['year']),authors=clean(r['authors']),tasks=tasks(t,r.get('abstract') or ''))
