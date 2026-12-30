import hashlib
import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager

from read_public import ROOT,STOP,UA,AN

class TransferError(RuntimeError):
    def __init__(self,status,exitcode,received):
        self.status = status
        self.exitcode = exitcode
        self.received = received
        super().__init__(f'HTTP {status}, curl {exitcode}, bytes {received}')

def public_range(url,start,end,size,rate_kib):
    if not url.startswith(AN+'data/') or not re.fullmatch(r'[A-Za-z0-9_]+\.tar\.gz',url[len(AN+'data/'):]):
        raise ValueError('unrecognized URL')
    if not 0<=start<end<=size or end-start>16*1024**2 or not 16<=rate_kib<=2048:
        raise ValueError('invalid range or rate')
    check_pause()
    needed=end-start
    timeout=90+int(2*needed/(rate_kib*1024))
    args = [
        'curl.exe' if os.name=='nt' else 'curl','--disable','--proto','=https','--proto-redir','=https',
        '--max-redirs','5','-fsSL','--include','--limit-rate',f'{rate_kib}k','-A',UA,'-H','Accept-Encoding: identity',
        '--max-time',str(timeout),'--connect-timeout','20','--max-filesize',str(needed),
        '--range',f'{start}-{end-1}','-w','%{stderr}CVR%{http_code}',url
    ]
    result=subprocess.run(args,capture_output=True,timeout=timeout+10)
    match=re.search(rb'CVR(\d{3})',result.stderr)
    code=int(match[1]) if match else 0
    if result.returncode or code!=206:
        raise TransferError(code,result.returncode,len(result.stdout))
    headers=result.stdout[:-needed]
    current=headers.rstrip(b'\r\n').split(b'\r\n\r\n')[-1]
    expected=f'bytes {start}-{end-1}/{size}'.encode('ascii')
    ranges=re.findall(rb'^content-range:[ \t]*([^\r\n]+)',current,re.I|re.M)
    if not headers.endswith(b'\r\n\r\n') or len(ranges)!=1 or ranges[0].strip()!=expected:
        raise ValueError('server returned a different range')
    return result.stdout[-needed:]

def check_pause():
    if STOP.is_file():
        raise InterruptedError('paused')

def local(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,160}',name):
        raise ValueError('invalid local state name')
    p=ROOT/name
    if p.is_symlink() or p.resolve().parent!=ROOT or (p.exists() and (not p.is_file() or p.stat().st_nlink!=1)):
        raise ValueError('state must be a regular file inside supplement')
    return p

@contextmanager
def exclusive(path):
    with path.open('a+b') as fp:
        fp.seek(0,os.SEEK_END)
        if not fp.tell():
            fp.write(b'\0')
            fp.flush()
        fp.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(fp.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(fp.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            yield
        finally:
            fp.seek(0)
            if os.name=='nt':
                msvcrt.locking(fp.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(fp.fileno(),fcntl.LOCK_UN)

def verify(fp,spec):
    if os.fstat(fp.fileno()).st_size!=spec['size']:
        raise ValueError('wrong archive size')
    fp.seek(0)
    sha=hashlib.sha256()
    while True:
        check_pause()
        chunk=fp.read(2*1024**2)
        if not chunk:
            break
        sha.update(chunk)
    if sha.hexdigest()!=spec['sha256']:
        raise ValueError('wrong archive SHA-256')
    fp.seek(0)

def download(spec,log,rate_kib,window_mib,reserve_mib,cache_mib):
    if not all(isinstance(n,int) for n in (rate_kib,window_mib,reserve_mib,cache_mib)):
        raise ValueError('integer transfer limits expected')
    if not 1<=window_mib<=16 or not 16<=rate_kib<=2048 or cache_mib<1 or reserve_mib<0:
        raise ValueError('transfer limits')
    path=local('pack-'+spec['sha256']+'.part')
    size=spec['size']
    pos=path.stat().st_size if path.is_file() else 0
    if pos>size:
        raise ValueError('oversized archive prefix')
    cached=sum(p.stat().st_size for p in ROOT.glob('pack-*.part')if p.is_file())
    if cached+size-pos>cache_mib*1024**2:
        raise OSError(f'compressed cache needs {cached+size-pos} bytes')
    if shutil.disk_usage(ROOT).free<size-pos+reserve_mib*1024**2:
        raise OSError('insufficient space for compressed archive')
    failures=0
    with path.open('ab')as fp:
        while pos<size:
            check_pause()
            if shutil.disk_usage(ROOT).free<size-pos+reserve_mib*1024**2:
                raise OSError('disk reserve')
            end=min(size,pos+window_mib*1024**2)
            try:
                blob=public_range(AN+spec['path'],pos,end,size,rate_kib)
            except TransferError as exc:
                log('transfer_error',offset=pos,status=exc.status,exitcode=exc.exitcode)
                failures+=1
                if exc.status in (401,403,429,451) or 400<=exc.status<500 or failures>=3:
                    raise
                time.sleep(20*failures)
                continue
            if fp.tell()!=pos or len(blob)!=end-pos or fp.write(blob)!=len(blob):
                raise IOError('archive write error')
            fp.flush()
            os.fsync(fp.fileno())
            log('range',start=pos,end=end,sha256=hashlib.sha256(blob).hexdigest())
            pos=end
            failures=0
            if pos<size:
                time.sleep(4.5)
    return path
