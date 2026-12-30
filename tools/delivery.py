import argparse,datetime,hashlib,http.client,json,re,time
from shared import ROOT,atomic,pack

def check(version,port):
    if not re.fullmatch('[0-9a-f]{16}',version)or not 1024<=port<=65535:raise ValueError('bundle or port')
    base=ROOT/'publish'
    if base.absolute()!=base.resolve():raise ValueError('publish directory')
    info=json.loads((base/'metadata'/(version+'.json')).read_bytes())
    name='CVImage-pages-'+version+'.zip'
    size=info['size']
    sha=info['sha256']
    if info['filename']!=name or info['version']!=version or not re.fullmatch('[0-9a-f]{64}',sha):raise ValueError('bundle')
    start=time.monotonic()
    def request(method='GET',span=None):
        con=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
        headers={'Range':span}if span else {}
        con.request(method,'/'+name,headers=headers)
        res=con.getresponse()
        if res.status!=(206 if span else 200)or res.getheader('ETag')!='"'+sha+'"':raise ValueError((res.status,res.reason))
        if res.getheader('Content-Type')!='application/zip' or res.getheader('Accept-Ranges')!='bytes':raise ValueError('download headers')
        if res.getheader('Content-Disposition')!='attachment; filename="'+name+'"':raise ValueError('filename')
        if not span and int(res.getheader('Content-Length'))!=size:raise ValueError('size')
        return con,res
    con,res=request('HEAD')
    res.read()
    con.close()
    for span,offset,length,magic in [('bytes=0-79',0,80,b'PK\x03\x04'),('bytes=-22',size-22,22,b'PK\x05\x06')]:
        con,res=request(span=span)
        if res.getheader('Content-Range')!=f'bytes {offset}-{offset+length-1}/{size}':raise ValueError('range')
        data=res.read(length+1)
        con.close()
        if len(data)!=length or not data.startswith(magic):raise ValueError('ZIP header')
    print('ZIP ranges verified',name,size,flush=True)
    con,res=request()
    got=0
    digest=hashlib.sha256()
    while True:
        chunk=res.read(2**20)
        if not chunk:break
        digest.update(chunk)
        got+=len(chunk)
        if got%(1024**3)==0:print('verified bytes',got,flush=True)
    con.close()
    if got!=size or digest.hexdigest()!=sha:raise ValueError('download digest')
    proof=base/(name+'.sha256')
    text=(sha+'  '+name+'\n').encode()
    if proof.is_symlink()or proof.exists()and proof.read_bytes()!=text:raise ValueError('conflicting checksum')
    if not proof.exists():atomic(proof,text)
    record=dict(version=version,size=size,sha256=sha,transport='loopback',header=True,ranges=True,seconds=round(time.monotonic()-start,2),verified=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'))
    atomic(ROOT/'logs'/('delivery-'+version+'.json'),pack(record).encode())
    print('Verified ZIP download',pack(record),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('version')
    parser.add_argument('--port',type=int,default=19144)
    args=parser.parse_args()
    check(args.version,args.port)
