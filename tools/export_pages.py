import argparse,hashlib,os,re,shutil,sys
from pathlib import Path
from shared import ROOT,read,media_file

sys.path.insert(0,str(ROOT))
import pack_index

def offline(meta):
    base=ROOT/'publish'
    if base.resolve()!=base.absolute():raise ValueError('publish directory')
    paths=[base]+sorted(p for p in base.iterdir()if re.fullmatch('[a-f0-9]{16}',p.name)and p.is_dir())
    for parent in paths:
        file=parent/'offline.manifest.json'
        if not media_file(file,base,set(),False):continue
        ref=read(file)
        if ref.get('catalog_sha256')!=meta['catalog_sha256']or ref['counts']!=meta['counts']:continue
        src=parent/'offline'
        if src.resolve()!=src.absolute():raise ValueError('offline directory')
        if not media_file(src/'index.html',src,set(),False):continue
        if hashlib.sha256((src/'index.html').read_bytes()).hexdigest()[:16]!=ref['version']:raise ValueError('offline version')
        print('Offline',src.relative_to(ROOT).as_posix(),ref['version'],flush=True)
        return src
    raise FileNotFoundError('No matching frozen offline edition in publish/')

def stream(archive,destination):
    total=0
    digest=hashlib.sha256()
    for data in archive.span(0,archive.size):
        if destination is not None and destination.write(data)!=len(data):raise IOError('short write')
        digest.update(data)
        total+=len(data)
    if total!=archive.size or digest.hexdigest()!=archive.digest:raise ValueError('archive digest')

def run(version,folder):
    path=pack_index.index_path(version).with_suffix('.json')
    media_file(path,path.parent,set())
    meta=read(path)
    if meta['version']!=version:raise ValueError('wrong edition')
    layout,archive=pack_index.load(offline(meta),version)
    actual=(archive.size,archive.filename,archive.digest,len(layout.files),layout.manifest['catalog_sha256'],layout.manifest['counts'])
    if actual!=tuple(meta[k]for k in ('size','filename','sha256','files','catalog_sha256','counts')):raise ValueError('metadata')
    if folder is None:
        stream(archive,None)
    else:
        folder=folder.absolute()
        if not folder.is_dir() or folder.resolve()!=folder:raise ValueError('choose an existing destination folder without symlinks')
        target=folder/archive.filename
        tmp=target.with_suffix('.zip.partial')
        if target.exists()or target.is_symlink()or tmp.exists()or tmp.is_symlink():raise FileExistsError(str(target))
        reserve=(6 if os.stat(folder).st_dev==os.stat(ROOT).st_dev else 1)*2**30
        if shutil.disk_usage(folder).free<archive.size+reserve:raise OSError('not enough disk space for the ZIP and reserve')
        with tmp.open('xb')as stream_out:
            stream(archive,stream_out)
            stream_out.flush()
            os.fsync(stream_out.fileno())
        with tmp.open('rb')as data:
            if hashlib.file_digest(data,'sha256').hexdigest()!=archive.digest:raise ValueError('disk verification')
        if os.name=='nt':tmp.rename(target)
        else:
            os.link(tmp,target)
            tmp.unlink()
        print(target)
    print('Verified',archive.digest,archive.filename,archive.size,'bytes')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Check a CVImage ZIP or export it to an existing directory.')
    parser.add_argument('version')
    parser.add_argument('--to',type=Path,metavar='DIRECTORY')
    args=parser.parse_args()
    run(args.version,args.to)
