import argparse,hashlib,http.client,json,math,re,zipfile
from shared import ROOT,LOG,atomic,pack
from release import manifest,folder,readjs

def run(site,version,port):
    if version:
        if not re.fullmatch('[0-9a-f]{16}',version):raise ValueError('bundle')
        z=zipfile.ZipFile(ROOT/'publish/metadata'/(version+'.zip'))
        doc=json.loads(z.read('manifest.json'))['site']
        get=lambda s:z.read('index/'+s)
    else:
        directory=folder(site)
        doc=manifest(site)
        get=lambda s:(directory/s).read_bytes()
    files=doc['files']
    html=get('index.html')
    if hashlib.sha256(html).hexdigest()[:16]!=doc['version']:raise ValueError('entry')
    cfg=json.loads(re.search(rb'<script id="library"[^>]*>(.*?)</script>',html,re.S)[1])
    if port and not 1024<=port<=65535:raise ValueError('port')
    report=dict(version=doc['version'],verified_over_http=bool(port),views={})
    for name in ('methods','gallery','posters','slides'):
        rows=[]
        link=cfg['first'][name]
        seen=set()
        while link:
            if link in seen or not re.fullmatch(r'v/\w+-[a-f0-9]{16}\.js',link):raise ValueError(link)
            seen.add(link)
            data=readjs(get(link))[1]
            rows.extend(data['items'])
            link=data.get('next')
        def measure(start,check=False):
            sizes={}
            actual=0
            for r in rows[start:start+9]:
                token=r[5]
                if ':'in token:
                    digest,x,y=token.split(':')
                    path='p/'+digest+'.bin'
                    actual+=int(y)
                else:
                    path='m/'+token[:2]+'/'+token+'.webp'
                    actual+=files[path][0]
                sizes[path]=files[path][0]
            if check and port:
                for path,size in sizes.items():
                    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
                    conn.request('GET','/'+path,headers={'Range':'bytes=0-15'}if path.startswith('p/')else {})
                    res=conn.getresponse()
                    data=res.read()
                    conn.close()
                    if res.status!=200 or len(data)!=size or hashlib.sha256(data).hexdigest()[:16]!=files[path][1]:raise ValueError('whole response '+path)
            return dict(files=len(sizes),bytes=sum(sizes.values()),images=actual)
        rolling=[measure(i)for i in range(48,len(rows)-8,9)]
        if not rolling:continue
        def summary(column,q):
            return sorted(r[column]for r in rolling)[max(0,math.ceil(len(rolling)*q)-1)]
        report['views'][name]=dict(count=len(rows),first=measure(0),after48=measure(48,True),windows=len(rolling),
           median=summary('bytes',.5),p95=summary('bytes',.95),median_requests=summary('files',.5),p95_requests=summary('files',.95),
           multiples=round(sum(r['bytes'] for r in rolling)/sum(r['images']for r in rolling),2))
    if version:z.close()
    if port:atomic(LOG/('traffic-'+doc['version']+'.json'),pack(report).encode())
    print(pack(report))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    option=parser.add_mutually_exclusive_group(required=True)
    option.add_argument('--site')
    option.add_argument('--bundle')
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    run(args.site,args.bundle,args.port)
