import bisect,hashlib,io,os,zipfile
from types import SimpleNamespace
from pathlib import Path
import build
import release

class Layout(build.Output):
    def __init__(self,source,max_files=build.PAGE_BUDGET):
        super().__init__(None,False)
        self.entries={}
        self.media_root=source.resolve()
        if not self.media_root.is_relative_to(build.ROOT):raise ValueError('unknown media root')
        settings=SimpleNamespace(compact=True,plan=False,verify=True,media=self.media_root,max_files=max_files)
        self.manifest=build.assemble(self,settings)

    def write(self,name,raw):
        if not release.SAFE.fullmatch(name):raise ValueError(name)
        if isinstance(raw,str):raw=raw.encode()
        self.entries[name]=raw
        self.track(name,len(raw),build.digest(raw))
        return name

    def pack_group(self,name,raw,buffer,paths):
        self.origins[name]=tuple(paths[code]for code,data in buffer)
        self.track(name,len(raw),build.digest(raw))

    def map_image(self,name,src,size,code):
        self.origins[name]=(src,)
        self.track(name,size,code)
        return True

    def read(self,name):
        if name in self.entries:return self.entries[name]
        paths=self.origins[name]
        value=b''.join(path.read_bytes()for path in paths)
        sha=hashlib.sha256(value).hexdigest()
        if [len(value),sha[:16]]!=self.files[name] or hasattr(self,'sums') and self.sums[name]!=sha:raise ValueError('media changed '+name)
        return value

class ZipWriter:
    def __init__(self,layout):
        self.layout=layout
        self.size=0
        self.offsets=[]
        self.parts=[]
        self.payload=None
        self.sha=hashlib.sha256()
        self.block=bytearray()
        with zipfile.ZipFile(self,'w',compression=zipfile.ZIP_STORED,allowZip64=True)as z:
            for i,name in enumerate(sorted(layout.files),1):
                if i%5000==0:print('ZIP layout',i,'/',len(layout.files),flush=True)
                raw=layout.read(name)
                meta=zipfile.ZipInfo(name,(2024,1,1,0,0,0))
                meta.create_system=3
                meta.external_attr=0o100644<<16
                meta.file_size=len(raw)
                with z.open(meta,'w')as target:
                    self.flush()
                    self.payload=name
                    target.write(raw)
                    self.payload=None
        self.flush()
        self.digest=self.sha.hexdigest()
        self.filename='CVImage-pages-'+layout.manifest['version']+'.zip'

    def write(self,chunk):
        n=len(chunk)
        if not n:return 0
        if self.payload is None:self.block.extend(chunk)
        else:
            if n!=self.layout.files[self.payload][0]:raise ValueError('split media')
            self.offsets.append(self.size)
            self.parts.append(self.payload)
        self.sha.update(chunk)
        self.size+=n
        return n

    def flush(self):
        if not self.block:return
        self.offsets.append(self.size-len(self.block))
        self.parts.append(bytes(self.block))
        self.block.clear()

    def span(self,start,stop):
        if not 0<=start<=stop<=self.size:raise ValueError('archive bounds')
        i=bisect.bisect_right(self.offsets,start)-1
        while start<stop:
            item=self.parts[i]
            data=item if isinstance(item,bytes) else self.layout.read(item)
            left=start-self.offsets[i]
            right=min(stop-self.offsets[i],len(data))
            if right<=left:raise ValueError('archive cursor')
            yield data[left:right]
            start+=right-left
            i+=1

    def verify(self):
        print('Verifying ZIP directory and CRCs',flush=True)
        with Reader(self) as stream,zipfile.ZipFile(stream)as z:
            found={item.filename:item.file_size for item in z.infolist()}
            if len(z.infolist())!=len(found)or found!={k:v[0]for k,v in self.layout.files.items()}:raise ValueError('ZIP directory')
            bad=z.testzip()
            if bad:raise ValueError('ZIP CRC '+bad)
        print('ZIP verified',self.filename,self.size,self.digest,flush=True)

class Reader(io.RawIOBase):
    def __init__(self,archive):
        super().__init__()
        self.archive=archive
        self.offset=0

    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.offset

    def seek(self,offset,whence=0):
        pos=[0,self.offset,self.archive.size][whence]+offset
        if pos<0:raise OSError('negative archive offset')
        self.offset=pos
        return pos

    def read(self,size=-1):
        if self.offset>=self.archive.size:return b''
        end=self.archive.size if size is None or size<0 else min(self.archive.size,self.offset+size)
        value=b''.join(self.archive.span(self.offset,end))
        self.offset=end
        return value

def prepare(site,zipfile_needed=False):
    print('Preparing compact layout',flush=True)
    layout=Layout(site)
    print('Verifying compact site',layout.manifest['version'],flush=True)
    release.check('compact preview',True,mapped=layout)
    archive=None
    if zipfile_needed:
        archive=ZipWriter(layout)
        archive.verify()
    return layout,archive
