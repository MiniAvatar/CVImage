import gzip
import hashlib
import io
import json
import os
import re
import tarfile
import time
import zlib
from pathlib import Path

from PIL import Image

from diagram import AN, PACKS, ROOT, rows
from ranges import check_pause, download as fetch_pack, exclusive, local, verify

FORMAT = re.compile(r'data/(ICLR|ICML|NeurIPS)_(202[45])_((?:accept|icml_202[45])_(?:oral|poster|spotlight|spotlightposter))\.tar\.gz')
SPECS = {}
for _spec in json.loads((ROOT/'db_manifest.json').read_bytes())['files']:
    _key = _spec['path']
    if not FORMAT.fullmatch(_key):
        continue
    if PACKS[_key]['size']!=_spec['size'] or PACKS[_key]['lfs']['oid']!=_spec['sha256']:
        raise ValueError('conflicting release manifest')
    SPECS[_key] = _spec
if len(SPECS)!=18:
    raise ValueError('incomplete release manifest')

def archive_info(archive):
    name = str(archive)
    if not name.startswith('data/'):
        name='data/'+name
    if not name.endswith('.tar.gz'):
        name+='.tar.gz'
    if name not in SPECS:
        raise ValueError('unknown conference or decision')
    return SPECS[name]

def member_name(row,spec):
    name = spec['path']
    venue,year,section = FORMAT.fullmatch(name).groups()
    uid = row['dataset_id']
    num = str(row['number'])
    if not re.fullmatch(r'[a-zA-Z0-9_-]{8,20}',uid) or not re.fullmatch('[1-9][0-9]{0,2}',num):
        raise ValueError('invalid source ID or figure number')
    if not re.fullmatch('c[0-9a-f]{12}',row['pid']):
        raise ValueError('invalid paper ID')
    path = f'OpenReview/{venue}/figures/{year}/{section}/{uid}/Figure{num}.png'
    expected = dict(member=path,venue=venue,year=int(year),archive=name,archive_sha256=spec['sha256'],archive_size=spec['size'],dataset='ghzlmc/DiagramBank-Anon',img_paper='https://openreview.net/forum?id='+uid,img_pdf='https://openreview.net/pdf?id='+uid,image_url=AN+name)
    if any(row.get(k)!=v for k,v in expected.items()):
        raise ValueError('figure and archive metadata disagree')
    if not re.match(r'^(?:Figure|Fig[.]?)\s*'+num+r'(?:[.:\s]|$)',row['caption'],re.I) or len(row['caption'])<30:
        raise ValueError('invalid caption')
    urls = {
        'ICLR':'https://proceedings.iclr.cc/paper_files/paper/'+year+'/',
        'ICML':'https://proceedings.mlr.press/v'+('235' if year=='2024' else '267')+'/',
        'NeurIPS':'https://proceedings.neurips.cc/paper_files/paper/'+year+'/'
    }
    if not row['source'].startswith(urls[venue]) and row['source']!=row['img_paper']:
        raise ValueError('wrong proceedings')
    return path

def select(spec,selection=None,allowed=None):
    if selection is None:
        selection = rows(ROOT/'diagram_queue.jsonl')
    if allowed is not None:
        allowed=set(allowed)
    out={}
    for r in selection:
        if r.get('archive')!=spec['path'] or (allowed is not None and r['pid'] not in allowed):
            continue
        path=member_name(r,spec)
        if path in out and out[path]!=r:
            raise ValueError('conflicting member '+path)
        out[path]=r
    return out

def stamp(row):
    keys=('archive_sha256','member','pid','source','img_paper','number','title','caption','authors')
    return hashlib.sha256(json.dumps([row[k] for k in keys],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def check_png(blob):
    if not blob.startswith(b'\x89PNG\r\n\x1a\n') or not blob.endswith(b'\0\0\0\0IEND\xaeB\x60\x82'):
        raise ValueError('PNG framing')
    with Image.open(io.BytesIO(blob)) as image:
        width,height=image.size
        if image.format!='PNG' or width*height>35000000 or width<230 or height<75 or width>height*17 or height>width*8:
            raise ValueError('PNG size')
        if getattr(image,'is_animated',False):
            raise ValueError('unexpected animation')
        image.verify()
    with Image.open(io.BytesIO(blob)) as image:
        image.load()
    return [width,height]

class Limited:
    def __init__(self,fp,limit):
        self.fp=fp
        self.left=limit
        self.check_at=limit
    def read(self,n):
        if self.left<=self.check_at:
            check_pause()
            self.check_at=self.left-16*1024**2
        if n<0 or n>self.left:
            raise ValueError('archive expansion limit')
        data=self.fp.read(n)
        self.left-=len(data)
        return data

def deliver(source,spec,wanted,callback,log,*,prefix=False):
    pending=dict(wanted)
    done=0
    rejected=0
    deferred=0
    seen=set()
    reader=Limited(source,2*spec['size']+64*1024**2)
    with tarfile.open(fileobj=reader,mode='r|',bufsize=65536 if not prefix else 512) as stream:
        for entry in stream:
            path=entry.name
            if path not in wanted:
                continue
            check_pause()
            if path in seen:
                raise ValueError('duplicate archive entry '+path)
            seen.add(path)
            row=wanted[path]
            info=dict(pid=row['pid'],member=path,key=stamp(row),bytes=entry.size)
            if entry.type not in (tarfile.REGTYPE,tarfile.AREGTYPE) or entry.issparse() or not 128<=entry.size<=16*1024**2:
                rejected+=1
                log('reject',**info,reason='unexpected archive member type or size')
                continue
            with stream.extractfile(entry)as inp:
                blob=inp.read()
            if len(blob)!=entry.size:
                raise IOError('incomplete member '+path)
            digest=hashlib.sha256(blob).hexdigest()
            try:
                dims=check_png(blob)
            except (OSError,SyntaxError,ValueError,Image.DecompressionBombError) as exc:
                rejected+=1
                log('reject',**info,sha256=digest,reason=str(exc)[:120])
                continue
            item=dict(row,sha256=digest,source_size=dims,tar_offset=entry.offset_data,archive_verified=not prefix)
            try:
                accepted=callback(item,blob)
            except BaseException as exc:
                log('callback_error',**info,sha256=digest,reason=type(exc).__name__)
                raise
            if accepted is False:
                deferred+=1
                log('deferred',**info,sha256=digest)
            else:
                log('done',**info,sha256=digest,size=dims)
                done+=1
                del pending[path]
            if prefix and not pending:
                break
    if not prefix:
        while reader.read(65536):
            pass
    missing=sorted(set(wanted)-seen)
    if missing:
        log('missing',members=missing)
    return dict(done=done,rejected=rejected,deferred=deferred,missing=missing,pending=sorted(pending))

def successes(path):
    if not path.exists():
        return set()
    keys=set()
    with path.open('r+b') as fp:
        while True:
            pos=fp.tell()
            line=fp.readline()
            if not line:
                break
            if not line.endswith(b'\n'):
                fp.truncate(pos)
                break
            record=json.loads(line)
            if record['event']=='done':
                keys.add(record['key'])
    return keys

def run(callback,archive,allowed=None,*,selection=None,source=None,download=False,state='main',keep=False,rate_kib=384,window_mib=8,reserve_mib=1024,cache_mib=128):
    spec=archive_info(archive)
    if not re.fullmatch('[a-zA-Z0-9_-]{1,40}',state):
        raise ValueError('invalid state')
    if source is not None and download:
        raise ValueError('choose a local source or a download')
    if source is None and not download:
        raise ValueError('provide source=path or explicitly enable download')
    if not callable(callback):
        raise ValueError('callback required')
    logpath=local('stream-'+state+'-'+spec['sha256'][:16]+'.jsonl')
    snapshot=local('queue-'+state+'-'+spec['sha256'][:16]+'.jsonl')
    lockpath=local('stream.lock')
    def log(event,**fields):
        record=dict(time=int(time.time()),event=event,archive=spec['path'],**fields)
        with logpath.open('ab')as fp:
            fp.write(json.dumps(record,separators=(',',':')).encode()+b'\n')
            fp.flush()
            os.fsync(fp.fileno())
    with exclusive(lockpath):
        if selection is None:
            if not snapshot.is_file():
                original=select(spec)
                if not original:
                    raise ValueError('no eligible figures in this archive')
                tmp=local(snapshot.name+'.writing')
                with tmp.open('wb') as fp:
                    for item in original.values():
                        fp.write(json.dumps(item,ensure_ascii=False,separators=(',',':')).encode()+b'\n')
                    fp.flush()
                    os.fsync(fp.fileno())
                tmp.replace(snapshot)
            selection=rows(snapshot)
        wanted=select(spec,selection,allowed)
        prior=successes(logpath)
        todo={path:r for path,r in wanted.items()if stamp(r) not in prior}
        counts=dict(archive=spec['path'],selected=len(wanted),skipped=len(wanted)-len(todo))
        if not todo:
            return dict(**counts,done=0,rejected=0,deferred=0,missing=[],pending=[])
        check_pause()
        log('start',selected=len(wanted),needed=len(todo))
        try:
            if source is not None:
                path=Path(source)
                if not path.is_file() or path.is_symlink():
                    raise ValueError('local archive file required')
            else:
                path=fetch_pack(spec,log,rate_kib,window_mib,reserve_mib,cache_mib)
            with path.open('rb')as fp:
                verify(fp,spec)
                log('verified',sha256=spec['sha256'],bytes=spec['size'])
                with gzip.GzipFile(fileobj=fp,mode='rb')as zipped:
                    result=deliver(zipped,spec,todo,callback,log)
            if download and not keep and not result['pending'] and path==local('pack-'+spec['sha256']+'.part'):
                path.unlink()
            log('end',done=result['done'],pending=len(result['pending']))
            return dict(**counts,**result)
        except BaseException as exc:
            log('stopped',reason=type(exc).__name__)
            raise

def openhoi(callback):
    row=json.loads((ROOT/'openhoi.json').read_bytes())
    spec=archive_info(row['archive'])
    data=(ROOT/'neurips.part').read_bytes()+(ROOT/'neurips.next').read_bytes()
    if hashlib.sha256(data).hexdigest()!='6cb3970e1d7997d051b3967776361d22095a8cdabade7739c2b2db7671fdb2ac':
        raise ValueError('sample prefix digest')
    out=zlib.decompressobj(31).decompress(data,1024**2)
    def checked(r,blob):
        if r['sha256']!='ca62ee4085beb6ccdbbb2d6eb11cd2e9896d3170ded546ddeb3667898b8c5378' or blob!=(ROOT/'0biUwyjKkm_f1.png').read_bytes():
            raise ValueError('OpenHOI image differs from sample')
        return callback(r,blob)
    events=[]
    def log(event,**fields):
        events.append(dict(event=event,**fields))
    result=deliver(io.BytesIO(out),spec,select(spec,[row]),checked,log,prefix=True)
    return dict(**result,events=events,archive_verified=False)
