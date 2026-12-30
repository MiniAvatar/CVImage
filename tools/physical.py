import argparse,hashlib,os,shutil,sys,zipfile
from types import SimpleNamespace
from shared import ROOT,atomic,save

sys.path.insert(0,str(ROOT))
import build,pack_index,release
from webpackage import ZipWriter
from export_pages import stream

class Pages(build.Output):
    def __init__(self,site,offline,reserve):
        out=release.folder(site)
        self.media_root=release.folder(offline)
        if not site.startswith('publish/') or not offline.startswith('publish/') or out==self.media_root:raise ValueError('site')
        if out.exists() and any(out.iterdir()):raise FileExistsError('Use an empty destination '+site)
        reference=release.manifest(offline)
        if reference['catalog_sha256']!=hashlib.sha256((ROOT/'catalog/library.json.gz').read_bytes()).hexdigest():raise ValueError('catalog')
        if not self.media_root.with_suffix('.sha256').is_file():raise ValueError('missing verified offline edition')
        if shutil.disk_usage(ROOT).free<reserve*2**30+2*reference['bytes']:raise OSError('space')
        super().__init__(out,False,reserve=reserve)
        self.entries={}
        self.checked=set()
        settings=SimpleNamespace(compact=True,plan=False,verify=True,hardlinks=True,media=self.media_root,max_files=build.PAGE_BUDGET)
        self.manifest=build.assemble(self,settings)
        if self.manifest['counts']!=reference['counts']:raise ValueError('counts')
        save(release.receipt(site),self.manifest)
        print('Wrote',site,self.manifest['version'],len(self.files),'files',self.manifest['bytes'],'bytes',flush=True)
        release.check(site,True,True)
        self.sums={name:sha for sha,name in (line.split('  ',1) for line in out.with_suffix('.sha256').read_text('utf8').splitlines())}
        if set(self.sums)!=set(self.files):raise ValueError('sums')

    def map_image(self,name,src,size,code):
        self.origins[name]=(src,)
        return False

    def pack_group(self,name,raw,buffer,paths):
        self.origins[name]=tuple(paths[code]for code,_ in buffer)
        build.Output.write(self,name,raw)

    def write(self,name,raw):
        self.entries[name]=raw.encode()if isinstance(raw,str)else raw
        return super().write(name,raw)

    def read(self,name):
        if name in self.entries:raw=self.entries[name]
        else:raw=release.file_at(self.dest,name,self.checked).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=self.sums[name]:raise ValueError('changed '+name)
        return raw

def publish_zip(layout,reserve):
    archive=ZipWriter(layout)
    pack_index.persist(layout,archive)
    target=ROOT/'publish'/archive.filename
    tmp=target.with_suffix('.zip.partial')
    if target.exists()or target.is_symlink()or tmp.exists()or tmp.is_symlink():raise FileExistsError(archive.filename)
    if shutil.disk_usage(ROOT).free<archive.size+reserve*2**30:raise OSError('space')
    print('Writing',target.name,archive.size,'bytes',flush=True)
    with tmp.open('xb')as out:
        stream(archive,out)
        out.flush()
        os.fsync(out.fileno())
    print('Reading back ZIP and verifying members',flush=True)
    with tmp.open('rb')as data:
        if hashlib.file_digest(data,'sha256').hexdigest()!=archive.digest:raise ValueError('zip checksum')
    with zipfile.ZipFile(tmp)as z:
        if z.namelist()!=sorted(layout.files):raise ValueError('archive listing')
        for item in z.infolist():
            name=item.filename
            if item.file_size!=layout.files[name][0] or hashlib.sha256(z.read(item)).hexdigest()!=layout.sums[name]:raise ValueError('member '+name)
    if os.name=='nt':tmp.rename(target)
    else:
        os.link(tmp,target)
        tmp.unlink()
    proof=target.with_suffix('.zip.sha256')
    data=(archive.digest+'  '+target.name+'\n').encode()
    if proof.is_symlink()or proof.exists()and proof.read_bytes()!=data:raise ValueError('checksum conflict')
    if not proof.exists():atomic(proof,data)
    print('Verified',archive.filename,archive.size,archive.digest,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--site',default='publish/pages')
    parser.add_argument('--offline',default='publish/offline')
    parser.add_argument('--reserve',type=float,default=8)
    a=parser.parse_args()
    if not 1<=a.reserve<=10000:raise ValueError('reserve')
    publish_zip(Pages(a.site,a.offline,a.reserve),a.reserve)
