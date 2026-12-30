import collections
import datetime
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zlib
from ingest import BASE, clean

URL='https://drops.dagstuhl.de/storage/artifacts/dblp/xml/2026/dblp-2026-12-01.xml.gz'
SIZE=1126649675
VOLUME='2026-12-01'
STORE=BASE/'public'
CONFERENCES='ppopp fast dac hpca micro sc asplos isca usenix eurosys hpdc sigcomm mobicom infocom nsdi ccs eurocrypt sp crypto uss ndss pldi popl sigsoft sosp oopsla kbse icse issta osdi fm sigmod kdd icde sigir vldb stoc soda cav focs lics mm siggraph vr visualization aaai ijcai nips acl icml iclr cscw chi huc uist www rtss'.split()
JOURNALS='pacmpl pacmse pacmhci imwut pacmmod pvldb'.split()
MATCH=re.compile(rb'<(inproceedings|article)\b[^>]*?\bkey="(conf/(?:'+b'|'.join(k.encode() for k in CONFERENCES)+rb')/[^"]+|journals/(?:'+b'|'.join(k.encode() for k in JOURNALS)+rb')/[^"]+)"[^>]*>')
FIELD=re.compile(rb'<(title|author|year|booktitle|pages|ee|crossref|volume|number|journal|url)(?:\s[^>]*)?>(.*?)</\1>',re.S)
KEEP=re.compile(rb'<year>202[456]</year>')

def parse(record):
    fields=collections.defaultdict(list)
    for k,v in FIELD.findall(record):
        value=re.sub(rb'<[^>]+>',b'',v).decode('utf8')
        value=clean(re.sub(r' \d{4}$','',value)) if k==b'author' else clean(value)
        fields[k.decode()].append(value)
    return {k:v if k in ['ee','author'] else v[0] for k,v in fields.items()}

def reduce_xml(gz,partial=False):
    state=zlib.decompressobj(16+zlib.MAX_WBITS)
    h=hashlib.sha256()
    buffer=b''
    n=0
    report=0
    start=time.monotonic()
    while True:
        raw=gz.read(512*1024)
        if not raw:
            break
        h.update(raw)
        n+=len(raw)
        buffer+=state.decompress(raw)
        if len(buffer)>36000000:
            raise RuntimeError('XML record too large')
        pos=max(buffer.rfind(b'</inproceedings>'),buffer.rfind(b'</article>'))
        if pos<0:
            if len(buffer)>1000000:
                marker=max(buffer.rfind(b'<inproceedings '),buffer.rfind(b'<article '))
                buffer=buffer[marker:] if marker>=0 else buffer[-64:]
            continue
        pos=buffer.find(b'>',pos)+1
        for match in MATCH.finditer(buffer,0,pos):
            stop=buffer.find(b'</'+match[1]+b'>',match.end())
            if stop<0 or not KEEP.search(buffer,match.end(),stop):
                continue
            fields=parse(buffer[match.end():stop])
            if not fields.get('title') or not fields.get('author'):
                continue
            yield dict(key=match[2].decode('utf8'),**fields)
        buffer=buffer[pos:]
        if n-report>67108864:
            if shutil.disk_usage(BASE).free<12884901888:
                raise RuntimeError('shared disk reserve reached')
            report=n
            print(n,'of',SIZE,'bytes after',round(time.monotonic()-start),'s',flush=True)
    if not partial and (n!=SIZE or not state.eof):
        raise RuntimeError('incomplete archive: '+str(n))
    yield dict(size=n,complete=n==SIZE and state.eof,sha256=h.hexdigest(),url=URL,version=VOLUME,retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat())

def save_prefix():
    path=STORE/'dblp-2026-12-01.xml.gz.partial'
    output=STORE/'dblp-prefix.jsonl.gz'
    info=STORE/'dblp-prefix-receipt.json'
    loc=output.with_suffix('.gz.new')
    counts=collections.Counter()
    if info.exists() and output.exists() and json.loads(info.read_text('utf8'))['size']==path.stat().st_size:
        return
    metadata=None
    with path.open('rb') as source,gzip.open(loc,'wt',encoding='utf8',compresslevel=5) as out:
        for record in reduce_xml(source,partial=True):
            if 'sha256'in record:
                metadata=record
                continue
            out.write(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n')
            counts[record['key'].split('/')[1]]+=1
    if not metadata or path.stat().st_size!=metadata['size']:
        raise RuntimeError('prefix changed during read')
    metadata.update(counts=counts)
    loc.replace(output)
    info.write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf8')
    print('Complete records',sum(counts.values()),'sources',len(counts),'bytes',output.stat().st_size)

def ranges(start,reserve):
    header=STORE/'dblp-2026-12-01.headers'
    retries=0
    while start<SIZE:
        if (BASE/'halt-dblp').exists():
            raise RuntimeError('operator pause')
        if shutil.disk_usage(BASE).free<reserve:
            raise RuntimeError('insufficient shared disk reserve')
        end=min(SIZE-1,start+33554431)
        span=str(start)+'-'+str(end)
        args=['curl.exe' if os.name=='nt' else 'curl','--disable','--fail','--silent','--show-error','--proto','=https','--max-time','520','--connect-timeout','20','--max-filesize',str(end-start+1),'--limit-rate','900K','--range',span,'-H','Accept-Encoding: identity','-D',str(header),'-A','CVImage/1.0 (academic bibliography, official snapshot)',URL]
        res=subprocess.run(args,capture_output=True)
        info=header.read_text('latin1') if header.exists() else ''
        match=re.search(r'(?im)^Content-Range:\s*bytes\s+(\d+)-(\d+)/(\d+)',info)
        if not match or tuple(map(int,match.groups()))!=(start,end,SIZE):
            if re.search(r'(?m)^HTTP/\S+ (?:40[0134]|429|451|50[03])\b',info) or res.returncode==0:
                raise RuntimeError('range access unavailable')
            retries+=1
            if retries>2:
                raise RuntimeError('failed to obtain range')
            time.sleep(45)
            continue
        if not res.stdout or len(res.stdout)>end-start+1:
            raise RuntimeError('bad range size')
        yield res.stdout
        start+=len(res.stdout)
        retries=0
        print(start,'/',SIZE,'compressed bytes',flush=True)
        time.sleep(5)

def archive():
    path=STORE/'dblp-2026-12-01.xml.gz.partial'
    start=path.stat().st_size if path.exists() else 0
    for data in ranges(start,16106127360):
        with path.open('ab') as dst:
            dst.write(data)
    return path

class StreamingArchive:
    def __init__(self,path):
        self.stored=path.open('rb')
        self.chunks=ranges(path.stat().st_size,12884901888)
        self.pending=b''
        self.offset=0
    def read(self,n):
        data=self.stored.read(n)
        if data:
            return data
        if self.offset>=len(self.pending):
            self.pending=next(self.chunks,b'')
            self.offset=0
        start=self.offset
        self.offset+=n
        return self.pending[start:self.offset]
    def __enter__(self):
        return self
    def __exit__(self,*exc):
        self.stored.close()
        self.chunks.close()

def collect(stream=False):
    file=STORE/'dblp-selected.jsonl.gz'
    receipt=STORE/'dblp-receipt.json'
    if file.exists() and receipt.exists():
        print('Already done',receipt.read_text('utf8')[:250])
        return
    if shutil.disk_usage(BASE).free<(12 if stream else 15)*1024**3:
        raise RuntimeError('insufficient disk reserve')
    STORE.mkdir(exist_ok=True)
    loc=file.with_suffix(file.suffix+'.new')
    counts=collections.Counter()
    metadata=None
    compressed=STORE/'dblp-2026-12-01.xml.gz.partial' if stream else archive()
    saved=compressed.stat().st_size
    reader=StreamingArchive(compressed) if stream else compressed.open('rb')
    with reader as source,gzip.open(loc,'wt',encoding='utf8',compresslevel=5) as dst:
        for result in reduce_xml(source):
            if 'sha256' in result:
                metadata=result
                continue
            dst.write(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
            counts[result['key'].split('/')[1]]+=1
    if not metadata or not metadata['complete']:
        raise RuntimeError('incomplete download')
    loc.replace(file)
    metadata.update(counts=counts,streamed_bytes=SIZE-saved)
    receipt.write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf8')
    if compressed.resolve().parent==STORE.resolve() and compressed.name=='dblp-2026-12-01.xml.gz.partial' and compressed.stat().st_size==saved and 0<saved<=SIZE and file.stat().st_size>1000000:
        compressed.unlink()
    print('Verified XML',metadata['size'],'bytes',sum(counts.values()),'rows',file.stat().st_size,'bytes on disk')

if __name__=='__main__':
    if '--prefix' in sys.argv:
        save_prefix()
    else:
        collect('--stream' in sys.argv)
