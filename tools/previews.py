import gzip,io,base64
from PIL import Image
from shared import *

def generate():
    output=ROOT/'docs/previews'
    media=read(CACHE/'media.json')
    docs=json.loads(gzip.decompress((ROOT/'catalog/library.json.gz').read_bytes()))
    front=set(docs['picks'][:12])
    leads={}
    labels={'c054a6ab81d81-2':'diin','c0241f5d7c693-5':'pmce','ccc3207fcccfe-poster':'mim-refiner','cdaaca63e144b-slides':'videoprism'}
    codes={}
    for p in docs['papers']:
        for f in p['figures']:
            if f['id'] in labels:codes[labels[f['id']]]=f['full']
            if f['id'] in front:
                data=(ROOT/media[f['full']][1]).read_bytes()
                if hashlib.sha256(data).hexdigest()[:16]!=f['full']:raise ValueError(f['id'])
                with Image.open(io.BytesIO(data)) as im:
                    im.thumbnail((432,288),Image.Resampling.LANCZOS)
                    stream=io.BytesIO()
                    im.save(stream,format='WEBP',quality=76,method=6)
                    leads[f['thumb']]=[f['full'],base64.b64encode(stream.getvalue()).decode()]
        for a in p['assets']:
            if a['id'] in labels:codes[labels[a['id']]]=a['frames'][5 if a['type']=='slides' else 0][0]
    if len(codes)!=len(labels):raise ValueError('missing preview')
    if len(leads)!=len(front):raise ValueError('missing lead')
    atomic(ROOT/'catalog/leads.json.gz',gzip.compress(pack(leads).encode(),mtime=0))
    for key,code in codes.items():
        source=ROOT/media[code][1]
        data=source.read_bytes()
        if hashlib.sha256(data).hexdigest()[:16]!=code:raise ValueError(key)
        with Image.open(io.BytesIO(data)) as im:
            im.thumbnail((1120,850),Image.Resampling.LANCZOS)
            if im.size!=Image.open(io.BytesIO(data)).size:
                stream=io.BytesIO()
                im.save(stream,format='WEBP',quality=88,method=5)
                data=stream.getvalue()
            atomic(output/(key+'.webp'),data)
            print(key,im.size,len(data))

if __name__=='__main__':generate()
