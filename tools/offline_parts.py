import argparse,hashlib,os,shutil,zipfile
from shared import ROOT,atomic,pack,read
from release import folder,manifest,file_at,SAFE

def digest(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def place(path,raw):
    if path.is_symlink()or path.exists()and path.read_bytes()!=raw:raise FileExistsError(path)
    if not path.exists():atomic(path,raw)

def create(offline,reserve):
    base=folder(offline)
    if base.name!='offline' or not offline.startswith('publish/'):raise ValueError('offline source')
    doc=manifest(offline)
    files=doc['files']
    prefix='CVImage-offline-'+doc['version']
    archive=base.parent
    parents=set()
    receipt=base.with_suffix('.manifest.json')
    sums=base.with_suffix('.sha256')
    if any(p.resolve()!=p.absolute()for p in [base,receipt,sums])or doc!=read(receipt):raise ValueError('release metadata')
    expected={n:h for h,n in (line.split('  ',1)for line in sums.read_text('utf8').splitlines())}
    if set(expected)!=set(files):raise ValueError('file list')
    extra={receipt.name:receipt,sums.name:sums}
    totals={k:(v.stat().st_size,digest(v))for k,v in extra.items()}
    for name,(size,code)in sorted(files.items(),key=lambda q:(q[0].startswith('m/'),q[0])):
        if not SAFE.fullmatch(name)or expected[name][:16]!=code:raise ValueError('file digest '+name)
        totals['offline/'+name]=(size,expected[name])
    groups=[[]]
    used=0
    for name,(size,sha)in totals.items():
        charge=size+2*len(name)+160
        if used+charge>1800*2**20 or len(groups[-1])>=60000:
            groups.append([])
            used=0
        groups[-1].append(name)
        used+=charge
    printed=[]
    def verify(path,names):
        if path.is_symlink()or path.stat().st_size>=2**31:raise ValueError('part size')
        with zipfile.ZipFile(path)as z:
            if z.namelist()!=names:raise ValueError('unexpected member list')
            for name in names:
                size,sha=totals[name]
                if z.getinfo(name).file_size!=size or hashlib.sha256(z.read(name)).hexdigest()!=sha:raise ValueError('bad member '+name)
    for i,part in enumerate(groups,1):
        target=archive/(prefix+f'-{i:02d}of{len(groups):02d}.zip')
        temp=target.with_suffix('.zip.partial')
        if target.is_symlink()or temp.is_symlink():raise ValueError('pack path')
        if target.exists():verify(target,part)
        else:
            if shutil.disk_usage(archive).free<reserve*2**30+2**31:raise OSError('disk space')
            if not temp.exists():
                with temp.open('xb')as out:
                    with zipfile.ZipFile(out,'w',allowZip64=False)as z:
                        for name in part:
                            file=extra[name] if name in extra else file_at(base,name[8:],parents)
                            raw=file.read_bytes()
                            if (len(raw),hashlib.sha256(raw).hexdigest())!=totals[name]:raise ValueError('changed file '+name)
                            info=zipfile.ZipInfo(name,(2024,1,1,0,0,0))
                            info.create_system=3
                            info.external_attr=0o100644<<16
                            z.writestr(info,raw,compress_type=zipfile.ZIP_STORED if name.endswith(('.gz','.webp'))else zipfile.ZIP_DEFLATED,compresslevel=4)
                    out.flush()
                    os.fsync(out.fileno())
            verify(temp,part)
            if os.name=='nt':temp.rename(target)
            else:
                os.link(temp,target)
                temp.unlink()
        info=dict(file=target.name,sha256=digest(target),size=target.stat().st_size,members=len(part))
        print(pack(info),flush=True)
        printed.append(info)
    place(archive/(prefix+'.sha256'),''.join(p['sha256']+'  '+p['file']+'\n' for p in printed).encode())
    place(archive/(prefix+'.json'),pack(dict(version=doc['version'],catalog_sha256=doc['catalog_sha256'],counts=doc['counts'],parts=printed)).encode())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--offline',default='publish/offline')
    parser.add_argument('--reserve',type=float,default=8)
    a=parser.parse_args()
    if not 1<=a.reserve<=10000:raise ValueError('reserve')
    create(a.offline,a.reserve)
