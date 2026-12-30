import argparse,base64,hashlib,ipaddress,re,threading,gzip as codec,sys,functools
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--port',type=int,default=18943)
parser.add_argument('--lan')
parser.add_argument('--site',default='dist')
parser.add_argument('--measure',action='store_true')
parser.add_argument('--whole-packs',action='store_true')
parser.add_argument('--compact-memory',action='store_true')
parser.add_argument('--zip-download',action='store_true')
parser.add_argument('--save-bundle',action='store_true')
parser.add_argument('--bundle')
a=parser.parse_args()
if a.measure and a.lan:raise SystemExit('Measurements are loopback only')
if a.bundle and a.compact_memory:raise SystemExit('Choose a saved package or a fresh build')
if a.save_bundle and not(a.compact_memory and a.zip_download):raise SystemExit('Use --save-bundle with --compact-memory --zip-download')
if a.zip_download and not(a.compact_memory or a.bundle):raise SystemExit('Use --zip-download with --compact-memory or --bundle')
if (a.compact_memory or a.bundle) and a.lan:raise SystemExit('Compact staging is loopback only')
site=(root/a.site).resolve()
if not site.is_relative_to(root) or not (site/'index.html').is_file():raise SystemExit('Choose a completed build')
layout=archive=None
stream_slot=threading.BoundedSemaphore(1)
if a.compact_memory or a.bundle:
    sys.path.insert(0,str(root/'tools'))
    if a.bundle:
        from pack_index import load
        layout,archive=load(site,a.bundle)
        if not a.zip_download:archive=None
    else:
        from webpackage import prepare
        layout,archive=prepare(site,a.zip_download)
        if a.save_bundle:
            from pack_index import persist
            persist(layout,archive)
    if archive:print('http://127.0.0.1:'+str(a.port)+'/'+archive.filename,flush=True)
paths=re.compile(r'(?:index\.html|404\.html|LICENSE\.txt|v/[a-zA-Z0-9]+-[a-f0-9]{16}\.js|m/[a-f0-9]{2}/[a-f0-9]{16}\.webp|p/[a-f0-9]{16}\.bin)')
mimes={'.js':'text/javascript; charset=utf-8','.html':'text/html; charset=utf-8','.webp':'image/webp','.bin':'application/octet-stream','.txt':'text/plain; charset=utf-8'}
allow=[ipaddress.ip_network('127.0.0.0/8')]
if a.lan:
    ip=ipaddress.ip_address(a.lan)
    if not any(ip in ipaddress.ip_network(cidr) for cidr in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):raise ValueError('Only a private LAN is allowed')
    allow.append(ipaddress.ip_network(a.lan+'/24',strict=False))

@functools.lru_cache(maxsize=10)
def packed_media(path):
    return layout.read(path)

class Server(ThreadingHTTPServer):
    request_queue_size=48
    allow_reuse_address=False

    def verify_request(self,request,client):
        return any(ipaddress.ip_address(client[0]) in block for block in allow)

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='CVImage'
    sys_version=''

    def log_message(self,*args):pass

    def do_GET(self):
        try:self.send_asset(True)
        except (ConnectionError,TimeoutError,BrokenPipeError):self.close_connection=True

    def do_HEAD(self):
        self.send_asset(False)

    def send_package(self,body):
        if self.headers.get('Host','') not in ('127.0.0.1:'+str(a.port),'localhost:'+str(a.port)):return self.send_error(404)
        if self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):return self.send_error(403)
        size=archive.size
        start,stop=0,size
        ranges=self.headers.get('Range')
        if ranges:
            bounds=re.fullmatch(r'bytes=(\d*)-(\d*)',ranges)
            if not bounds or not any(bounds.groups()):return self.send_error(416)
            if bounds[1]:
                start=int(bounds[1])
                if bounds[2]:stop=min(size,int(bounds[2])+1)
            else:start=max(0,size-int(bounds[2]))
            if not 0<=start<stop<=size:return self.send_error(416)
        if body and not stream_slot.acquire(blocking=False):return self.send_error(503)
        try:
            self.send_response(206 if ranges else 200)
            if ranges:self.send_header('Content-Range',f'bytes {start}-{stop-1}/{size}')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Type','application/zip')
            self.send_header('Content-Length',str(stop-start))
            self.send_header('Content-Disposition','attachment; filename="'+archive.filename+'"')
            self.send_header('ETag','"'+archive.digest+'"')
            self.send_header('Cache-Control','private, no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.end_headers()
            if body:
                for block in archive.span(start,stop):self.wfile.write(block)
        finally:
            if body:stream_slot.release()

    def send_asset(self,body):
        path=urlsplit(self.path).path.lstrip('/') or 'index.html'
        if archive and path==archive.filename:return self.send_package(body)
        probe=a.measure and re.fullmatch(r'probe/[a-z0-9]{1,26}/(?:index\.html)?',path)
        if a.measure and path in ('measure.html','measure.js'):
            raw=(root/'tools'/path).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type',mimes[Path(path).suffix])
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'")
            self.end_headers()
            if body:self.wfile.write(raw)
            return
        if a.measure:path=re.sub(r'^(?:cold|probe)/[a-z0-9]{1,26}/','',path) or 'index.html'
        if not paths.fullmatch(path):return self.send_error(404)
        mime=mimes[Path(path).suffix]
        if layout:
            if path not in layout.files:return self.send_error(404)
            raw=packed_media(path) if path.startswith('p/') else layout.read(path)
            gzip=False
        else:
            src=(site/path).resolve()
            if not src.is_relative_to(site) or not src.is_file():return self.send_error(404)
            gzip=not probe and 'gzip' in self.headers.get('Accept-Encoding','') and Path(str(src)+'.gz').is_file()
            if gzip:src=Path(str(src)+'.gz')
            with src.open('rb') as stream:
                raw=stream.read()
        permit=''
        if path=='index.html':
            policy=layout.entries.get('_headers',b'') if layout else (site/'_headers').read_bytes()
            match=re.search(rb"script-src 'self'([^;\r\n]*)",policy)
            if match:
                for token in re.findall(rb"'sha256-[a-zA-Z0-9+/]{43}='",match[1]):
                    permit+=' '+token.decode('ascii')
        if probe:
            script=(root/'tools/probe.js').read_bytes().replace(b'\r\n',b'\n')
            permit+=" 'sha256-"+base64.b64encode(hashlib.sha256(script).digest()).decode()+"'"
            raw=raw.replace(b'</body>',b'<script>'+script+b'</script></body>')
        if not gzip and 'gzip' in self.headers.get('Accept-Encoding','') and path.endswith(('.html','.js')) and len(raw)>580:
            raw=codec.compress(raw,compresslevel=6,mtime=0)
            gzip=True
        n=len(raw)
        bounds=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        whole=a.whole_packs and path.startswith('p/')
        partial=bool(bounds and not gzip and not whole)
        if partial:
            start,end=int(bounds[1]),min(n-1,int(bounds[2] or n-1))
            if not 0<=start<=end:return self.send_error(416)
            raw=raw[start:end+1]
        self.send_response(206 if partial else 200)
        if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{n}')
        self.send_header('Accept-Ranges','none' if whole else 'bytes')
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-cache, must-revalidate' if path.endswith(('.html','.txt')) else 'public,max-age=31536000,immutable')
        if gzip:self.send_header('Content-Encoding','gzip')
        self.send_header('Vary','Accept-Encoding')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        ancestor="'self'" if a.measure else "'none'"
        self.send_header('Content-Security-Policy',f"default-src 'self'; script-src 'self'{permit}; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors {ancestor}; object-src 'none'")
        self.end_headers()
        if body:self.wfile.write(raw)

if __name__=='__main__':
    primary=Server(('127.0.0.1',a.port),Handler)
    if a.lan:
        second=Server((a.lan,a.port),Handler)
        threading.Thread(target=second.serve_forever,daemon=True).start()
    print('CVImage',a.site,a.port,a.lan or 'loopback',flush=True)
    primary.serve_forever()
