import hashlib,io,json,re,shutil,zipfile
import build,release
from shared import ROOT,pack,atomic,media_file
from webpackage import Layout,ZipWriter

folder=ROOT/'publish'/'metadata'

def index_path(version):
    if not re.fullmatch('[0-9a-f]{16}',version):raise ValueError('site version')
    if folder.resolve()!=folder.absolute():raise ValueError('metadata directory')
    return folder/(version+'.zip')

def encode(layout,archive):
    images={name:[p.stem for p in parts] for name,parts in layout.origins.items()}
    order=[len(p) if isinstance(p,bytes) else p for p in archive.parts]
    header=dict(format=1,site=layout.manifest,media=images,order=order,archive=archive.digest,length=archive.size)
    body=io.BytesIO()
    with zipfile.ZipFile(body,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5)as z:
        def save(name,data):
            item=zipfile.ZipInfo(name,(2024,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            z.writestr(item,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=5)
        save('manifest.json',pack(header))
        save('pages.sha256',''.join(sha+'  '+name+'\n' for name,sha in sorted(layout.sums.items())))
        save('zip-headers.bin',b''.join(part for part in archive.parts if isinstance(part,bytes)))
        for name,raw in sorted(layout.entries.items()):save('index/'+name,raw)
    return body.getvalue()

def decode(source,version,body):
    site=source.resolve()
    if not site.is_relative_to(ROOT)or site==ROOT:raise ValueError('source')
    layout=Layout.__new__(Layout)
    build.Output.__init__(layout,None,False)
    layout.entries={}
    layout.media_root=site
    layout.sums={}
    parents=set()
    with zipfile.ZipFile(io.BytesIO(body))as z:
        if sum(m.file_size for m in z.infolist())>300*1024**2:raise ValueError('large index')
        header=json.loads(z.read('manifest.json'))
        layout.manifest=header['site']
        if header['format']!=1 or layout.manifest['version']!=version:raise ValueError('index version')
        parts=io.BytesIO(z.read('zip-headers.bin'))
        for line in z.read('pages.sha256').decode().splitlines():
            sha,name=line.split('  ',1)
            if not release.SAFE.fullmatch(name) or not re.fullmatch('[0-9a-f]{64}',sha)or name in layout.sums:raise ValueError('invalid asset name')
            layout.sums[name]=sha
            size=layout.manifest['files'][name][0]
            layout.track(name,size,sha[:16])
            if name in header['media']:
                if not name.startswith(('m/','p/')):raise ValueError(name)
                paths=[]
                length=0
                for code in header['media'][name]:
                    if not re.fullmatch('[0-9a-f]{16}',code):raise ValueError('media token')
                    p=site/'m'/code[:2]/(code+'.webp')
                    length+=media_file(p,site,parents).st_size
                    paths.append(p)
                if not paths or length!=size:raise ValueError('size '+name)
                layout.origins[name]=tuple(paths)
            else:
                raw=z.read('index/'+name)
                if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('metadata '+name)
                layout.entries[name]=raw
    if version!=layout.files['index.html'][1]or layout.files!=layout.manifest['files']:raise ValueError('site mismatch')
    archive=ZipWriter.__new__(ZipWriter)
    archive.layout=layout
    archive.filename='CVImage-pages-'+version+'.zip'
    archive.size=0
    archive.offsets=[]
    archive.parts=[]
    archive.digest=header['archive']
    names=set()
    for entry in header['order']:
        archive.offsets.append(archive.size)
        if type(entry)is int:
            if entry<1 or entry>32*1024**2:raise ValueError('ZIP token')
            value=parts.read(entry)
            if len(value)!=entry:raise ValueError('ZIP records')
            archive.parts.append(value)
            archive.size+=entry
        else:
            if entry in names:raise ValueError('duplicate ZIP file')
            names.add(entry)
            archive.parts.append(entry)
            archive.size+=layout.files[entry][0]
    if parts.read(1)or names!=set(layout.files)or archive.size!=header['length']or not re.fullmatch('[a-f0-9]{64}',archive.digest):raise ValueError('ZIP layout')
    return layout,archive

def load(source,version):
    path=index_path(version)
    proof=path.with_suffix('.sha256')
    checked=set()
    if media_file(path,folder,checked).st_size>40*1024**2 or media_file(proof,folder,checked).st_size>1024:raise ValueError('index size')
    body=path.read_bytes()
    fingerprint=hashlib.sha256(body).hexdigest()
    if proof.read_text('ascii').strip()!=fingerprint+'  '+path.name:raise ValueError('index checksum')
    layout,archive=decode(source,version,body)
    print('Resumed ZIP',archive.filename,archive.size,archive.digest,flush=True)
    return layout,archive

def persist(layout,archive):
    version=layout.manifest['version']
    path=index_path(version)
    folder.mkdir(parents=True,exist_ok=True)
    body=encode(layout,archive)
    if len(body)>40*1024**2 or shutil.disk_usage(ROOT).free-len(body)<6*1024**3:raise ValueError('index budget')
    restored,copy=decode(layout.media_root,version,body)
    for field in ('entries','origins','files','manifest','sums'):
        if getattr(restored,field)!=getattr(layout,field):raise ValueError('changed '+field)
    for field in ('parts','offsets','size','digest','filename'):
        if getattr(copy,field)!=getattr(archive,field):raise ValueError('changed ZIP '+field)
    signature=(hashlib.sha256(body).hexdigest()+'  '+path.name+'\n').encode()
    note=pack(dict(version=version,filename=archive.filename,sha256=archive.digest,size=archive.size,
                   files=len(layout.files),counts=layout.manifest['counts'],catalog_sha256=layout.manifest['catalog_sha256']))
    for dst,data in [(path,body),(path.with_suffix('.sha256'),signature),(path.with_suffix('.json'),note.encode())]:
        if dst.is_symlink() or (dst.exists()and dst.read_bytes()!=data):raise ValueError('conflicting record')
        if not dst.exists():atomic(dst,data)
        if dst.read_bytes()!=data:raise ValueError('write verification')
    print('Verified release metadata',path.name,len(body),flush=True)
